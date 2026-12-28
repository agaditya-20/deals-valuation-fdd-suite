"""Interactive Streamlit deal room."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.market_data import fetch_fred_rates, fetch_nasdaq_primary
from src.sec_edgar import build_primary_extracts
from src.stage1_fdd import run_stage1
from src.stage2_lbo import run_lbo
from src.stage2_valuation import revalue_dcf, run_stage2
from src.stage3_exit import run_stage3


def _money(value: float) -> str:
    return f"-${abs(value):,.1f}M" if value < 0 else f"${value:,.1f}M"


def _football_field(valuation: dict, dcf_live: dict) -> go.Figure:
    comps = valuation["ev_ebitda_comp_price_range"]
    field = [
        ("DCF PGM", dcf_live["price_pgm"] * 0.95, dcf_live["price_pgm"] * 1.05, "#12324A"),
        ("DCF Exit Multiple", dcf_live["price_mult"] * 0.95, dcf_live["price_mult"] * 1.05, "#2F75B5"),
        ("Monte Carlo DCF", valuation["mc_percentiles"]["P25"], valuation["mc_percentiles"]["P75"], "#A855F7"),
        ("EV/EBITDA Comps", comps["Low"], comps["High"], "#22C55E"),
        ("LBO Ability-to-Pay (20% IRR)", valuation["lbo_ability_to_pay"]["implied_share_price"],
         valuation["lbo_ability_to_pay"]["implied_share_price"], "#F59E0B"),
    ]
    figure = go.Figure()
    methods = []
    for label, low, high, color in field:
        methods.append(label)
        if low == high:
            figure.add_trace(go.Scatter(
                x=[low], y=[label], mode="markers",
                marker={"color": color, "size": 14, "symbol": "line-ns"},
                name=label, showlegend=False,
                hovertemplate=f"{label}<br>$%{{x:.2f}}/share<extra></extra>",
            ))
            figure.add_annotation(x=high + 2.5, y=label, text=f"${low:,.2f}",
                                  showarrow=False, xanchor="left", font={"color": "#E2E8F0"})
        else:
            figure.add_trace(go.Bar(
                x=[high - low], base=[low], y=[label], orientation="h",
                marker_color=color, showlegend=False,
                hovertemplate=f"{label}<br>$%{{base:.2f}} – $%{{x:.2f}}/share<extra></extra>",
            ))
            figure.add_annotation(x=high + 2.5, y=label, text=f"${low:,.0f} – ${high:,.0f}",
                                  showarrow=False, xanchor="left", font={"color": "#E2E8F0"})
    figure.add_vline(x=valuation["current_price"], line_dash="dash", line_color="#C44E52",
                     annotation_text=f"Current ${valuation['current_price']:.2f}")
    figure.update_layout(
        title="Live Valuation Football Field",
        xaxis_title="Implied Share Price ($/share)",
        yaxis={"categoryorder": "array", "categoryarray": methods[::-1]},
        barmode="overlay", height=420, margin={"l": 10, "r": 130, "t": 55, "b": 35},
    )
    return figure


st.set_page_config(page_title="Lear Deals Valuation & FDD Suite", layout="wide")
st.title("Lear Corporation — Deals, Valuation & FDD Suite")
sec = build_primary_extracts(False)
quotes = fetch_nasdaq_primary(False)
fred = fetch_fred_rates(False)
stage1 = run_stage1(sec["annual"], sec["quarterly"])
quote = quotes.loc[quotes["Ticker"] == "LEA"].iloc[0]
sec["peers"] = sec["peers"].merge(
    quotes[["Ticker", "ClosingPrice", "Provenance"]].rename(columns={"ClosingPrice": "MarketPrice"}),
    on="Ticker", how="left",
)
sec["peers"]["MarketCap"] = sec["peers"]["MarketPrice"] * sec["peers"]["DilutedShares"]
valuation = run_stage2(stage1, sec["peers"], quote)
fred_sofr = (
    fred.loc[fred["Series"].eq("SOFR"), "SOFR"]
    if "Series" in fred.columns else fred.get("SOFR", pd.Series(dtype=float))
)
cached_sofr_values = pd.to_numeric(fred_sofr, errors="coerce").dropna()
base_sofr_pct = valuation["sofr"] * 100
matching_sofr_values = cached_sofr_values[np.isclose(cached_sofr_values, base_sofr_pct)]
sofr_default_pct = float(matching_sofr_values.iloc[-1]) if not matching_sofr_values.empty else base_sofr_pct
lbo = run_lbo(stage1, valuation)
stage3 = run_stage3(lbo)

tab1, tab2, tab3, tab4 = st.tabs([
    "Buy-Side FDD & Forensics", "Valuation & Football Field", "PE LBO Lab", "Exit Strategy & Waterfall",
])

with tab1:
    st.metric("QoE-Adjusted EBITDA", _money(stage1["qoe_ebitda"]))
    adjustment_table = pd.DataFrame({
        "Adjustment": list(stage1["qoe_adjustments"]),
        "Amount ($M)": list(stage1["qoe_adjustments"].values()),
    })
    st.dataframe(adjustment_table, width="stretch")
    metric1, metric2, metric3 = st.columns(3)
    metric1.metric("LTM Operating NWC Peg", _money(stage1["nwc_peg"]))
    metric2.metric("Purchase Price True-Up", _money(stage1["purchase_true_up"]))
    metric3.metric("FDD Adjusted Net Debt", _money(stage1["fdd_net_debt"]))

    waterfall = go.Figure(go.Waterfall(
        name="QoE EBITDA",
        orientation="v",
        measure=["absolute"] + ["relative"] * len(stage1["qoe_adjustments"]) + ["total"],
        x=["Reported EBITDA"] + list(stage1["qoe_adjustments"]) + ["QoE-Adjusted EBITDA"],
        y=[stage1["reported_ebitda"]] + list(stage1["qoe_adjustments"].values()) + [stage1["qoe_ebitda"]],
        text=[_money(stage1["reported_ebitda"])] +
             [_money(value) for value in stage1["qoe_adjustments"].values()] +
             [_money(stage1["qoe_ebitda"])],
        textposition="outside", connector={"line": {"color": "#778899"}},
        increasing={"marker": {"color": "#22C55E"}},
        decreasing={"marker": {"color": "#C44E52"}},
        totals={"marker": {"color": "#2F75B5"}},
    ))
    waterfall.update_layout(title="Interactive QoE EBITDA Bridge", yaxis_title="EBITDA ($M)", height=420)
    st.plotly_chart(waterfall, width="stretch")

    quarterly = stage1["quarterly_nwc"]
    nwc_chart = go.Figure()
    nwc_chart.add_trace(go.Bar(
        x=quarterly["Quarter"], y=quarterly["OperatingNWC"], name="Operating NWC",
        marker_color="#2F75B5", text=[f"${value:,.0f}" for value in quarterly["OperatingNWC"]],
        textposition="outside",
    ))
    nwc_chart.add_hline(y=stage1["nwc_peg"], line_dash="dash", line_color="#C44E52",
                         annotation_text=f"NWC Peg ${stage1['nwc_peg']:,.1f}M")
    nwc_chart.update_layout(title="8-Quarter Operating NWC", yaxis_title="Operating NWC ($M)",
                            height=420, showlegend=False)
    st.plotly_chart(nwc_chart, width="stretch")

with tab2:
    left, middle, right = st.columns(3)
    wacc_pct = left.slider("WACC", 6.0, 12.0, valuation["wacc"] * 100, 0.2, format="%.1f%%")
    growth_pct = middle.slider(
        "Terminal Growth", 1.0, 4.0, valuation["terminal_growth"] * 100, 0.2, format="%.1f%%",
    )
    exit_multiple = right.slider(
        "Exit Multiple", 5.0, 10.0, valuation["terminal_multiple"], 0.1, format="%.1fx",
    )
    dcf_live = revalue_dcf(valuation, stage1, wacc_pct / 100, growth_pct / 100, exit_multiple)
    metric1, metric2, metric3 = st.columns(3)
    metric1.metric("DCF PGM Per Share", f"${dcf_live['price_pgm']:,.2f}")
    metric2.metric("DCF Exit-Multiple Per Share", f"${dcf_live['price_mult']:,.2f}")
    metric3.metric("Monte Carlo Upside Probability", f"{valuation['prob_upside']:.1%}")
    st.plotly_chart(_football_field(valuation, dcf_live), width="stretch")
    peer_table = valuation["peer_comps"].drop(columns=["ClosingPrice"], errors="ignore").copy()
    peer_table.insert(0, "Company", peer_table["Ticker"].astype(str))
    peer_table["P_E"] = np.where(peer_table["NetIncome"] <= 0, "N/M", peer_table["P_E"].map(
        lambda value: f"{value:.1f}x" if pd.notna(value) else "N/M"
    ))
    st.dataframe(peer_table, width="stretch")

with tab3:
    entry_multiple = st.slider("Entry Multiple", 6.0, 10.0, 6.5, 0.25, format="%.2fx")
    exit_multiple_lbo = st.slider("LBO Exit Multiple", 5.0, 10.0, 6.5, 0.25, format="%.2fx")
    leverage = st.slider("Leverage Turns", 4.0, 6.5, 4.75, 0.25, format="%.2fx")
    sofr_pct = st.slider("SOFR", 2.0, 7.0, sofr_default_pct, 0.25, format="%.2f%%")
    lbo_live = run_lbo(stage1, valuation, entry_multiple, leverage, exit_multiple_lbo, sofr_pct / 100)
    metric1, metric2, metric3, metric4 = st.columns(4)
    metric1.metric("Year-5 Gross IRR", f"{lbo_live['gross_irr']:.1%}")
    metric2.metric("Year-5 Gross MOIC", f"{lbo_live['gross_moic']:.2f}x")
    metric3.metric("Entry Sponsor Equity", _money(lbo_live["sponsor_entry"]))
    metric4.metric("Year-5 Exit Sponsor Equity", _money(lbo_live["exit_equity"]))

    schedule = lbo_live["schedule"]
    debt_chart = go.Figure()
    for column, color in (("TLA", "#2F75B5"), ("TLB", "#3AAFA9"), ("Mezz", "#F59E0B"), ("RCF", "#A855F7")):
        debt_chart.add_trace(go.Bar(x=schedule["Year"], y=schedule[column], name=column, marker_color=color))
    debt_chart.add_trace(go.Scatter(
        x=schedule["Year"], y=schedule["NetDebt"], name="Net Debt", mode="lines+markers",
        yaxis="y2", line={"color": "#C44E52", "width": 3},
    ))
    debt_chart.update_layout(
        title="Interactive 6-Year Debt Paydown", barmode="stack", xaxis_title="Hold Year",
        yaxis_title="Debt Tranches ($M)", yaxis2={"title": "Net Debt ($M)", "overlaying": "y", "side": "right"},
        height=420,
    )
    st.plotly_chart(debt_chart, width="stretch")

    bridge = lbo_live["bridge"]
    bridge_names = ["Entry Sponsor Equity", "EBITDA Growth", "Multiple Expansion",
                    "Deleveraging & Cash", "NWC True-Up Credit", "Transaction Fees",
                    "Year-5 Exit Sponsor Equity"]
    bridge_values = [
        lbo_live["sponsor_entry"], bridge["EBITDA Growth"], bridge["Multiple Expansion"],
        bridge["Deleveraging & Cash"], bridge["NWC True-Up Credit"], bridge["Transaction Fees"],
        lbo_live["exit_equity"],
    ]
    bridge_chart = go.Figure(go.Waterfall(
        measure=["absolute", "relative", "relative", "relative", "relative", "relative", "total"],
        x=bridge_names, y=bridge_values, text=[_money(value) for value in bridge_values],
        textposition="outside", increasing={"marker": {"color": "#22C55E"}},
        decreasing={"marker": {"color": "#C44E52"}},
        totals={"marker": {"color": "#2F75B5"}},
    ))
    bridge_chart.update_layout(title="Year-5 Value Creation Bridge", yaxis_title="Sponsor Equity ($M)",
                               height=420)
    st.plotly_chart(bridge_chart, width="stretch")
    schedule_display = schedule.rename(columns={
        column: f"{column} ($M)" for column in ("EBITDA", "RCF", "TLA", "TLB", "Mezz",
                                                 "Interest", "CashFlow", "Cash", "NetDebt")
    })
    amount_format = {column: "${:,.1f}" for column in schedule_display.columns if column.endswith("($M)")}
    st.dataframe(schedule_display.style.format(amount_format), width="stretch")

with tab4:
    premium = st.slider("Strategic Premium", 0.0, 2.0, 1.0, 0.1, format="%.1fx")
    ipo_discount_pct = st.slider("IPO Discount", 0.0, 20.0, 10.0, 1.0, format="%.1f%%")
    carry_pct = st.slider("GP Carry", 10.0, 30.0, 20.0, 1.0, format="%.1f%%")
    preferred_pct = st.slider("Preferred Return", 6.0, 12.0, 8.0, 0.5, format="%.1f%%")
    live = run_stage3(
        lbo_live, strategic_premium=premium, ipo_discount=ipo_discount_pct / 100,
        carry=carry_pct / 100, pref=preferred_pct / 100, ipo_spread=0.06,
    )
    exit_rows = [
        {"Path": name, "Gross IRR": result["GrossIRR"], "Net LP IRR": result["NetLPIRR"],
         "MOIC": result["MOIC"]}
        for name, result in live["exits"].items()
    ]
    st.dataframe(pd.DataFrame(exit_rows).style.format({
        "Gross IRR": "{:.1%}", "Net LP IRR": "{:.1%}", "MOIC": "{:.2f}x",
    }), width="stretch")
    exit_chart = go.Figure()
    exit_names = list(live["exits"])
    exit_chart.add_trace(go.Bar(
        x=exit_names, y=[live["exits"][name]["GrossIRR"] for name in exit_names],
        name="Gross IRR", text=[f"{live['exits'][name]['GrossIRR']:.1%}" for name in exit_names],
        textposition="outside", marker_color="#2F75B5",
    ))
    exit_chart.add_trace(go.Bar(
        x=exit_names, y=[live["exits"][name]["NetLPIRR"] for name in exit_names],
        name="Net LP IRR", text=[f"{live['exits'][name]['NetLPIRR']:.1%}" for name in exit_names],
        textposition="outside", marker_color="#22C55E",
    ))
    exit_chart.update_layout(title="Interactive 3-Path Exit IRR Comparison",
                             yaxis_title="Gross / Net IRR", yaxis_tickformat=".0%", barmode="group", height=420)
    st.plotly_chart(exit_chart, width="stretch")

    waterfall_data = live["waterfall"]
    waterfall_chart = go.Figure()
    waterfall_chart.add_trace(go.Bar(
        x=["LP"], y=[waterfall_data["LP_Return_Capital"]], name="LP Return of Capital",
        marker_color="#12324A",
    ))
    waterfall_chart.add_trace(go.Bar(
        x=["LP"], y=[waterfall_data["LP_Preferred"]], name="LP Preferred Return",
        marker_color="#2F75B5",
    ))
    waterfall_chart.add_trace(go.Bar(
        x=["LP"], y=[waterfall_data["LP_Residual"]], name="LP Residual Share",
        marker_color="#38BDF8",
    ))
    waterfall_chart.add_trace(go.Bar(
        x=["GP"], y=[waterfall_data["GP_Carry"]], name="GP Carry",
        marker_color="#A855F7",
    ))
    waterfall_chart.add_trace(go.Bar(
        x=["MIP / Rollover"], y=[waterfall_data["Management_Rollover_and_MIP"]],
        name="Management MIP & Rollover", marker_color="#F59E0B",
    ))
    waterfall_chart.update_layout(
        title="Interactive LP / GP / MIP Waterfall", barmode="stack",
        yaxis_title="Exit Distributions ($M)", height=420,
    )
    st.plotly_chart(waterfall_chart, width="stretch")
