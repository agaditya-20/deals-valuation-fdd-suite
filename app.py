"""Interactive Streamlit deal room with a persistent unified control hub."""
from __future__ import annotations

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


@st.cache_data(show_spinner=False)
def _load_inputs() -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    sec = build_primary_extracts(False)
    quotes = fetch_nasdaq_primary(False)
    fred = fetch_fred_rates(False)
    sec["peers"] = sec["peers"].merge(
        quotes[["Ticker", "ClosingPrice", "Provenance"]].rename(
            columns={"ClosingPrice": "MarketPrice"}
        ),
        on="Ticker",
        how="left",
    )
    sec["peers"]["MarketCap"] = sec["peers"]["MarketPrice"] * sec["peers"]["DilutedShares"]
    return sec, quotes, fred


def _latest_fred(fred: pd.DataFrame, series: str, fallback: float) -> float:
    data = fred.copy()
    if "Series" in data.columns:
        data = data.loc[data["Series"].astype(str).str.upper().eq(series)]
    if series not in data.columns:
        return fallback
    data[series] = pd.to_numeric(data[series], errors="coerce")
    data = data.loc[data[series].notna()]
    if data.empty:
        return fallback
    date_column = next(
        (column for column in ("observation_date", "Date", "date") if column in data.columns),
        None,
    )
    if date_column is not None:
        data = data.sort_values(date_column)
    value = float(data[series].iloc[-1])
    return value / 100 if abs(value) > 1 else value


def _football_field(valuation: dict, dcf_live: dict) -> go.Figure:
    comps = valuation["ev_ebitda_comp_price_range"]
    ability = valuation["lbo_ability_to_pay"]["implied_share_price"]
    field = [
        ("DCF PGM", dcf_live["price_pgm"] * 0.95, dcf_live["price_pgm"] * 1.05, "#12324A"),
        ("DCF Exit Multiple", dcf_live["price_mult"] * 0.95, dcf_live["price_mult"] * 1.05, "#2F75B5"),
        ("Monte Carlo DCF", valuation["mc_percentiles"]["P25"], valuation["mc_percentiles"]["P75"], "#A855F7"),
        ("EV/EBITDA Comps", comps["Low"], comps["High"], "#22C55E"),
        ("LBO Ability-to-Pay (20% IRR)", ability, ability, "#F59E0B"),
    ]
    figure = go.Figure()
    methods = []
    for label, low, high, color in field:
        methods.append(label)
        if low == high:
            figure.add_trace(go.Scatter(
                x=[low], y=[label], mode="markers",
                marker={"color": color, "size": 15, "symbol": "diamond"},
                name=label, showlegend=False,
                hovertemplate=f"{label}<br>$%{{x:.2f}}/share<extra></extra>",
            ))
            annotation_x = high + 2.5
            annotation_anchor = "left"
            if label == "LBO Ability-to-Pay (20% IRR)" and low < valuation["current_price"]:
                annotation_x = low - 2.5
                annotation_anchor = "right"
            figure.add_annotation(
                x=annotation_x, y=label, text=f"${low:,.2f}",
                showarrow=False, xanchor=annotation_anchor, font={"color": "#E2E8F0"},
            )
        else:
            figure.add_trace(go.Bar(
                x=[high - low], base=[low], y=[label], orientation="h",
                marker_color=color, showlegend=False,
                hovertemplate=f"{label}<br>$%{{base:.2f}} – $%{{x:.2f}}/share<extra></extra>",
            ))
            figure.add_annotation(
                x=high + 2.5, y=label, text=f"${low:,.0f} – ${high:,.0f}",
                showarrow=False, xanchor="left", font={"color": "#E2E8F0"},
            )
    figure.add_vline(
        x=valuation["current_price"], line_dash="dash", line_color="#C44E52",
        annotation_text=f"Current ${valuation['current_price']:.2f}",
    )
    figure.update_layout(
        title="Live Valuation Football Field",
        xaxis_title="Implied Share Price ($/share)",
        yaxis={"categoryorder": "array", "categoryarray": methods[::-1]},
        barmode="overlay", height=420, margin={"l": 10, "r": 130, "t": 55, "b": 35},
    )
    return figure


def _reset_controls(defaults: dict) -> None:
    for key, value in defaults.items():
        st.session_state[key] = value


st.set_page_config(page_title="Lear Deals Valuation & FDD Suite", layout="wide")
st.title("Lear Corporation — Deals, Valuation & FDD Suite")
sec, quotes, fred = _load_inputs()
quote = quotes.loc[quotes["Ticker"] == "LEA"].iloc[0]
baseline_stage1 = run_stage1(sec["annual"], sec["quarterly"])
live_rf = _latest_fred(fred, "DGS10", 0.0425)
live_sofr = _latest_fred(fred, "SOFR", 0.0365)
baseline_valuation = run_stage2(
    baseline_stage1, sec["peers"], quote,
    rf=live_rf,
    sofr=live_sofr,
)
defaults = {
    "restructuring_credit_pct": 50.0,
    "include_impairments": True,
    "include_sbc": False,
    "include_standalone": False,
    "standalone_adjustment": 0.0,
    "nwc_peg_method": "mean",
    "nwc_collar_enabled": False,
    "nwc_collar": 100.0,
    "wacc_pct": baseline_valuation["wacc"] * 100,
    "growth_pct": baseline_valuation["terminal_growth"] * 100,
    "dcf_exit_multiple": baseline_valuation["terminal_multiple"],
    "entry_multiple": 6.5,
    "exit_multiple_lbo": 6.5,
    "leverage_turns": 4.75,
    "sofr_pct": baseline_valuation["sofr"] * 100,
    "advisory_fee_pct": 1.5,
    "financing_fee_pct": 2.5,
    "strategic_premium": 1.0,
    "ipo_discount_pct": 10.0,
    "ipo_spread_pct": 6.0,
    "carry_pct": 20.0,
    "preferred_pct": 8.0,
    "recap_enabled": False,
    "waterfall_exit_path": "Strategic Trade Sale",
    "waterfall_hold_year": 5,
}
st.sidebar.title("Unified Deal Controls")
st.sidebar.button("Reset all controls", on_click=_reset_controls, args=(defaults,))
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value

with st.sidebar.expander("1 · FDD, QoE & NWC", expanded=True):
    restructuring_credit_pct = st.slider(
        "Restructuring credit", 0.0, 100.0, step=5.0, format="%.0f%%",
        key="restructuring_credit_pct",
    )
    include_impairments = st.checkbox("Add back impairments", key="include_impairments")
    include_sbc = st.checkbox("Add back stock compensation", key="include_sbc")
    include_standalone = st.checkbox("Include standalone adjustment", key="include_standalone")
    standalone_adjustment = st.number_input(
        "Standalone adjustment ($M)", min_value=0.0, max_value=100.0, step=1.0,
        key="standalone_adjustment",
    )
    nwc_peg_method = st.selectbox(
        "NWC peg methodology", ["mean", "median", "latest", "seasonal"],
        key="nwc_peg_method",
    )
    nwc_collar_enabled = st.checkbox("Apply NWC true-up collar", key="nwc_collar_enabled")
    nwc_collar = st.number_input(
        "NWC collar ($M)", min_value=0.0, max_value=1000.0, step=10.0,
        key="nwc_collar", disabled=not nwc_collar_enabled,
    )

with st.sidebar.expander("2 · WACC & Valuation", expanded=False):
    wacc_pct = st.slider("WACC", 6.0, 12.0, step=0.2, format="%.1f%%", key="wacc_pct")
    growth_pct = st.slider(
        "Terminal Growth", 1.0, 4.0, step=0.2, format="%.1f%%", key="growth_pct",
    )
    dcf_exit_multiple = st.slider(
        "DCF Exit Multiple", 5.0, 10.0, step=0.1, format="%.1fx",
        key="dcf_exit_multiple",
    )

with st.sidebar.expander("3 · LBO & Financing", expanded=False):
    entry_multiple = st.slider(
        "Entry Multiple", 5.0, 10.0, step=0.25, format="%.2fx", key="entry_multiple",
    )
    exit_multiple_lbo = st.slider(
        "LBO Exit Multiple", 5.0, 10.0, step=0.25, format="%.2fx",
        key="exit_multiple_lbo",
    )
    leverage = st.slider(
        "Leverage Turns", 3.0, 7.0, step=0.25, format="%.2fx", key="leverage_turns",
    )
    sofr_pct = st.slider("SOFR", 2.0, 7.0, step=0.25, format="%.2f%%", key="sofr_pct")
    advisory_fee_pct = st.slider(
        "Buy-Side Advisory Fee", 0.5, 3.0, step=0.1, format="%.2f%%",
        key="advisory_fee_pct",
    )
    financing_fee_pct = st.slider(
        "Debt Financing Fee", 1.0, 4.0, step=0.1, format="%.2f%%",
        key="financing_fee_pct",
    )

with st.sidebar.expander("4 · Exit, Recap & Waterfall", expanded=False):
    premium = st.slider(
        "Strategic Premium", 0.0, 2.0, step=0.1, format="%.1fx",
        key="strategic_premium",
    )
    ipo_discount_pct = st.slider(
        "IPO Discount", 0.0, 20.0, step=1.0, format="%.1f%%", key="ipo_discount_pct",
    )
    ipo_spread_pct = st.slider(
        "IPO Underwriting Fee", 2.0, 10.0, step=0.5, format="%.1f%%",
        key="ipo_spread_pct",
    )
    carry_pct = st.slider("GP Carry", 10.0, 30.0, step=1.0, format="%.1f%%", key="carry_pct")
    preferred_pct = st.slider(
        "Preferred Return", 6.0, 12.0, step=0.5, format="%.1f%%", key="preferred_pct",
    )
    recap_enabled = st.checkbox("Enable Year-3 dividend recap", key="recap_enabled")
    waterfall_exit_path = st.selectbox(
        "Waterfall Exit Path",
        ["Strategic Trade Sale", "Secondary Buyout", "Dual-Track IPO"],
        key="waterfall_exit_path",
    )
    waterfall_hold_year = st.selectbox(
        "Waterfall Hold Year", [3, 4, 5, 6], key="waterfall_hold_year",
    )

stage1 = run_stage1(
    sec["annual"], sec["quarterly"],
    restructuring_credit=restructuring_credit_pct / 100,
    include_impairments=include_impairments,
    include_sbc=include_sbc,
    include_standalone=include_standalone,
    standalone_adjustment=standalone_adjustment,
    nwc_peg_method=nwc_peg_method,
    nwc_collar=nwc_collar if nwc_collar_enabled else None,
)
valuation = run_stage2(
    stage1, sec["peers"], quote,
    rf=baseline_valuation["rf"], sofr=sofr_pct / 100,
)
dcf_live = revalue_dcf(
    valuation, stage1, wacc_pct / 100, growth_pct / 100, dcf_exit_multiple,
)
lbo = run_lbo(
    stage1, valuation, entry_multiple, leverage, exit_multiple_lbo, sofr_pct / 100,
    advisory_fee_rate=advisory_fee_pct / 100,
    financing_fee_rate=financing_fee_pct / 100,
)
stage3 = run_stage3(
    lbo,
    strategic_premium=premium,
    ipo_discount=ipo_discount_pct / 100,
    ipo_spread=ipo_spread_pct / 100,
    carry=carry_pct / 100,
    pref=preferred_pct / 100,
    recap_enabled=recap_enabled,
)

tab1, tab2, tab3, tab4 = st.tabs([
    "Buy-Side FDD & Forensics", "Valuation & WACC", "PE LBO Lab", "Exit, Recap & Waterfall",
])

with tab1:
    metric1, metric2, metric3, metric4 = st.columns(4)
    metric1.metric("QoE-Adjusted EBITDA", _money(stage1["qoe_ebitda"]))
    metric2.metric("LTM Operating NWC Peg", _money(stage1["nwc_peg"]))
    metric3.metric("Purchase Price True-Up", _money(stage1["purchase_true_up"]))
    metric4.metric("FDD Adjusted Net Debt", _money(stage1["fdd_net_debt"]))
    st.subheader("QoE Adjustments")
    st.dataframe(pd.DataFrame({
        "Adjustment": list(stage1["qoe_adjustments"]),
        "Amount ($M)": list(stage1["qoe_adjustments"].values()),
    }), width="stretch")
    bridge = go.Figure(go.Waterfall(
        orientation="v",
        measure=["absolute"] + ["relative"] * len(stage1["qoe_adjustments"]) + ["total"],
        x=["Reported EBITDA"] + list(stage1["qoe_adjustments"]) + ["QoE-Adjusted EBITDA"],
        y=[stage1["reported_ebitda"]] + list(stage1["qoe_adjustments"].values())
          + [stage1["qoe_ebitda"]],
        text=[_money(stage1["reported_ebitda"])]
             + [_money(value) for value in stage1["qoe_adjustments"].values()]
             + [_money(stage1["qoe_ebitda"])],
        textposition="outside", increasing={"marker": {"color": "#22C55E"}},
        decreasing={"marker": {"color": "#C44E52"}},
        totals={"marker": {"color": "#2F75B5"}},
    ))
    bridge.update_layout(title="Live QoE EBITDA Bridge", yaxis_title="EBITDA ($M)", height=400)
    st.plotly_chart(bridge, width="stretch")
    quarterly = stage1["quarterly_nwc"]
    nwc_chart = go.Figure(go.Bar(
        x=quarterly["Quarter"], y=quarterly["OperatingNWC"], name="Operating NWC",
        text=[f"${value:,.0f}" for value in quarterly["OperatingNWC"]],
        textposition="outside", marker_color="#2F75B5",
    ))
    nwc_chart.add_hline(
        y=stage1["nwc_peg"], line_dash="dash", line_color="#C44E52",
        annotation_text=f"NWC Peg ${stage1['nwc_peg']:,.1f}M",
    )
    nwc_chart.update_layout(
        title=f"8-Quarter NWC · {stage1['nwc_peg_method'].title()} Peg",
        yaxis_title="Operating NWC ($M)", height=400,
    )
    st.plotly_chart(nwc_chart, width="stretch")
    forensic = pd.DataFrame({
        "Fiscal Year": stage1["altman_z"].index,
        "Altman Z": stage1["altman_z"].to_numpy(),
        "Beneish M": stage1["beneish_m"].reindex(stage1["altman_z"].index).to_numpy(),
        "Piotroski F": stage1["piotroski_f"].reindex(stage1["altman_z"].index).to_numpy(),
    })
    st.subheader("Accounting Forensics")
    st.dataframe(forensic, width="stretch")
    st.metric("Sloan Accrual Ratio", f"{stage1['sloan_accrual']:.1%}")

with tab2:
    metric1, metric2, metric3 = st.columns(3)
    metric1.metric("DCF PGM Per Share", f"${dcf_live['price_pgm']:,.2f}")
    metric2.metric("DCF Exit-Multiple Per Share", f"${dcf_live['price_mult']:,.2f}")
    metric3.metric("Monte Carlo Upside Probability", f"{valuation['prob_upside']:.1%}")
    st.plotly_chart(_football_field(valuation, dcf_live), width="stretch")
    wacc_rows = [
        ("Risk-free rate", f"{valuation['rf']:.2%}"),
        ("Unlevered beta", f"{valuation['unlevered_beta']:.2f}x"),
        ("Levered beta", f"{valuation['levered_beta']:.2f}x"),
        ("Equity risk premium", f"{valuation['equity_risk_premium']:.2%}"),
        ("Cost of equity", f"{valuation['cost_of_equity']:.2%}"),
        ("Cost of debt", f"{valuation['cost_of_debt']:.2%}"),
        ("Target debt / equity", f"{valuation['debt_to_equity']:.2f}x"),
        ("Calculated WACC", f"{valuation['wacc']:.2%}"),
        ("Live DCF WACC", f"{wacc_pct:.2f}%"),
    ]
    st.subheader("WACC Build")
    st.dataframe(pd.DataFrame(wacc_rows, columns=["Assumption", "Value"]), width="stretch")
    peer_table = valuation["peer_comps"].drop(columns=["ClosingPrice"], errors="ignore").copy()
    non_positive_earnings = pd.to_numeric(peer_table["NetIncome"], errors="coerce").le(0)
    peer_table.loc[non_positive_earnings, "P_E"] = np.nan
    peer_formats = {
        column: "${:,.1f}M"
        for column in ("Revenue", "EBITDA", "EBIT", "NetIncome", "Cash", "TotalDebt", "MarketCap", "EV")
        if column in peer_table.columns
    }
    peer_formats.update({
        column: "{:.2f}x"
        for column in ("EV_LTM_EBITDA", "EV_LTM_EBIT", "EV_Revenue")
        if column in peer_table.columns
    })
    if "DilutedShares" in peer_table.columns:
        peer_formats["DilutedShares"] = "{:,.2f}"
    if "MarketPrice" in peer_table.columns:
        peer_formats["MarketPrice"] = "${:,.2f}"
    peer_formats["P_E"] = "{:.1f}x"
    st.subheader("Comparable Companies")
    st.dataframe(peer_table.style.format(peer_formats, na_rep="N/M"), width="stretch")

with tab3:
    metric1, metric2, metric3, metric4 = st.columns(4)
    metric1.metric("Year-5 Gross IRR", f"{lbo['gross_irr']:.1%}")
    metric2.metric("Year-5 Gross MOIC", f"{lbo['gross_moic']:.2f}x")
    metric3.metric("Entry Sponsor Equity", _money(lbo["sponsor_entry"]))
    metric4.metric("Year-5 Exit Sponsor Equity", _money(lbo["exit_equity"]))
    schedule = lbo["schedule"]
    debt_chart = go.Figure()
    for column, color in (
        ("TLA", "#2F75B5"), ("TLB", "#3AAFA9"), ("Mezz", "#F59E0B"), ("RCF", "#A855F7"),
    ):
        debt_chart.add_trace(go.Bar(
            x=schedule["Year"], y=schedule[column], name=column, marker_color=color,
        ))
    debt_chart.add_trace(go.Scatter(
        x=schedule["Year"], y=schedule["NetDebt"], name="Net Debt", mode="lines+markers",
        yaxis="y2", line={"color": "#C44E52", "width": 3},
    ))
    debt_chart.update_layout(
        title="Six-Year LBO Debt Paydown", barmode="stack", xaxis_title="Hold Year",
        yaxis_title="Debt Tranches ($M)",
        yaxis2={"title": "Net Debt ($M)", "overlaying": "y", "side": "right"},
        height=400,
    )
    st.plotly_chart(debt_chart, width="stretch")
    bridge = lbo["bridge"]
    bridge_names = [
        "EBITDA Growth", "Multiple Expansion", "Deleveraging & Cash",
        "NWC True-Up Credit", "Transaction Fees",
    ]
    bridge_values = [float(bridge[name]) for name in bridge_names]
    bridge_chart = go.Figure(go.Waterfall(
        measure=["absolute"] + ["relative"] * len(bridge_names) + ["total"],
        x=["Entry Sponsor Equity"] + bridge_names + ["Exit Sponsor Equity"],
        y=[float(bridge["Entry Sponsor Equity"]), *bridge_values, float(bridge["Exit Sponsor Equity"])],
        text=[
            _money(float(bridge["Entry Sponsor Equity"])),
            *[_money(value) for value in bridge_values],
            _money(float(bridge["Exit Sponsor Equity"])),
        ],
        textposition="outside",
        increasing={"marker": {"color": "#22C55E"}},
        decreasing={"marker": {"color": "#C44E52"}},
        totals={"marker": {"color": "#2F75B5"}},
    ))
    bridge_chart.update_layout(
        title="Year-5 Value Creation Bridge",
        yaxis_title="Sponsor Equity Value ($M)", height=400,
    )
    st.plotly_chart(
        bridge_chart, width="stretch",
        alt="Year-5 sponsor equity bridge from entry to exit value",
    )
    matrix = lbo["sensitivity_matrices"]["Entry Multiple x Exit Multiple - IRR"]
    st.subheader("Gross IRR Sensitivity · Entry × Exit Multiple")
    sensitivity = go.Figure(go.Heatmap(
        z=matrix.to_numpy(dtype=float) * 100,
        x=[f"{value:.1f}x" for value in matrix.columns],
        y=[f"{value:.2f}x" for value in matrix.index],
        colorscale="RdYlGn", colorbar={"title": "IRR (%)"},
        text=np.round(matrix.to_numpy(dtype=float) * 100, 1), texttemplate="%{text:.1f}%",
    ))
    sensitivity.update_layout(xaxis_title="Exit Multiple", yaxis_title="Entry Multiple", height=400)
    st.plotly_chart(sensitivity, width="stretch")
    schedule_formats = {
        column: "${:,.1f}M"
        for column in schedule.select_dtypes(include=np.number).columns
        if column != "Year"
    }
    st.dataframe(schedule.style.format(schedule_formats), width="stretch")

with tab4:
    exits = stage3["exits"]
    exit_rows = [
        {"Path": name, "Gross IRR": result["GrossIRR"], "Net LP IRR": result["NetLPIRR"],
         "MOIC": result["MOIC"]}
        for name, result in exits.items() if name in ("Strategic Trade Sale", "Secondary Buyout", "Dual-Track IPO")
    ]
    st.dataframe(pd.DataFrame(exit_rows).style.format({
        "Gross IRR": "{:.1%}", "Net LP IRR": "{:.1%}", "MOIC": "{:.2f}x",
    }), width="stretch")
    recap = stage3["recap"]
    st.subheader("Dividend Recapitalization")
    st.dataframe(pd.DataFrame([{
        "Enabled": recap["Enabled"], "Interest Coverage": recap["InterestCoverage"],
        "Recap Proceeds ($M)": recap["Proceeds"],
        "Initial Equity De-Risked": recap["PercentInitialEquityDeRisked"],
        "Net LP IRR Uplift (bps)": recap["IRRUpliftBps"],
    }]).style.format({
        "Interest Coverage": "{:.2f}x", "Recap Proceeds ($M)": "${:,.1f}",
        "Initial Equity De-Risked": "{:.1%}", "Net LP IRR Uplift (bps)": "{:.0f}",
    }), width="stretch")
    sbo = stage3["sbo_feasibility"]
    st.subheader("Secondary Buyout Feasibility")
    st.dataframe(pd.DataFrame([{
        "Feasible": sbo["Feasible"], "Entry EV ($M)": sbo["EntryEV"],
        "Entry Debt ($M)": sbo["EntryDebt"], "Sponsor Equity ($M)": sbo["SponsorEquity"],
        "Projected Exit EBITDA ($M)": sbo["ProjectedExitEBITDA"],
        "Gross IRR": sbo["GrossIRR"], "Gross MOIC": sbo["GrossMOIC"],
    }]).style.format({
        "Entry EV ($M)": "${:,.1f}", "Entry Debt ($M)": "${:,.1f}",
        "Sponsor Equity ($M)": "${:,.1f}", "Projected Exit EBITDA ($M)": "${:,.1f}",
        "Gross IRR": "{:.1%}", "Gross MOIC": "{:.2f}x",
    }), width="stretch")
    selected_scenario = stage3["exit_scenarios"][waterfall_exit_path][waterfall_hold_year]
    waterfall = selected_scenario["Waterfall"]
    waterfall_chart = go.Figure(go.Waterfall(
        measure=["absolute"] + ["relative"] * 5 + ["total"],
        x=["Exit Equity", "LP Return of Capital", "LP Preferred", "LP Residual",
           "GP Carry", "Management Rollover & MIP", "Unallocated ($0)"],
        y=[
            waterfall["Total_Distributable_Exit_Equity"],
            -waterfall["LP_Return_Capital"], -waterfall["LP_Preferred"],
            -waterfall["LP_Residual"], -waterfall["GP_Carry"],
            -waterfall["Management_Rollover_and_MIP"], 0,
        ],
        text=[
            _money(waterfall["Total_Distributable_Exit_Equity"]),
            *[_money(-amount) for amount in (
                waterfall["LP_Return_Capital"], waterfall["LP_Preferred"],
                waterfall["LP_Residual"], waterfall["GP_Carry"],
                waterfall["Management_Rollover_and_MIP"],
            )],
            "$0.0M",
        ],
        textposition="outside",
        increasing={"marker": {"color": "#2F75B5"}},
        decreasing={"marker": {"color": "#A855F7"}},
        totals={"marker": {"color": "#22C55E"}},
    ))
    waterfall_chart.update_layout(
        title=(
            f"Distribution Waterfall — Year-{waterfall_hold_year} "
            f"{waterfall_exit_path} "
            f"({_money(waterfall['Total_Distributable_Exit_Equity'])})"
        ),
        yaxis_title="Exit Equity / Remaining Proceeds ($M)", height=400,
    )
    st.plotly_chart(waterfall_chart, width="stretch")
    st.dataframe(pd.DataFrame(stage3["timing"]).style.format({
        "GrossIRR": "{:.1%}", "NetLPIRR": "{:.1%}",
        "MOIC": "{:.2f}x", "NetLPMOIC": "{:.2f}x",
        "NetLPDistributions": "${:,.1f}M",
    }), width="stretch")
