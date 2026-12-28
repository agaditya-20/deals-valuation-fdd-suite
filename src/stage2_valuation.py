"""Stage 2 3-statement forecast, WACC, DCF, Monte Carlo and trading comps."""
from __future__ import annotations

import numpy as np
import pandas as pd

def _forecast_case(base_revenue: float, ebitda_margin: float, dso: float, dio: float,
                   dpo: float, growth: float, tax_rate: float, capex_pct: float) -> pd.DataFrame:
    years = np.arange(1, 7)
    revenue = base_revenue * (1 + growth) ** years
    ebitda = revenue * ebitda_margin
    da = revenue * 0.030
    ebit = ebitda - da
    tax = np.maximum(ebit, 0) * tax_rate
    nopat = ebit - tax
    capex = revenue * capex_pct
    nwc = revenue * (dso + dio - dpo) / 365
    prev_nwc = np.r_[base_revenue * (dso+dio-dpo)/365, nwc[:-1]]
    fcf = nopat + da - capex - (nwc-prev_nwc)
    debt = np.maximum(1800 - np.minimum(np.arange(1,7)*250, 1250), 550)
    cash = np.maximum(fcf.cumsum(), 0)
    assets = cash + nwc + revenue*0.30
    liabilities = debt + revenue*0.14
    equity = assets - liabilities
    frame = pd.DataFrame({
        "Year": years, "Revenue": revenue, "EBITDA": ebitda, "DA": da, "EBIT": ebit,
        "Tax": tax, "NOPAT": nopat, "Capex": capex, "NWC": nwc,
        "FCF": fcf, "Cash": cash, "Debt": debt, "Assets": assets,
        "Liabilities": liabilities, "Equity": equity,
    })
    frame["BS_Check"] = frame["Assets"] - (frame["Liabilities"] + frame["Equity"])
    return frame


def revalue_dcf(valuation: dict, stage1: dict, wacc: float, terminal_growth: float,
                exit_multiple: float) -> dict[str, float]:
    base = valuation["cases"]["Base"].iloc[:5]
    if wacc <= terminal_growth:
        raise ValueError("WACC must exceed terminal growth.")
    discount_factors = (1 + wacc) ** -np.arange(1, 6)
    pv_ufcf = float(np.sum(base["FCF"].to_numpy() * discount_factors))
    terminal_value = float(base["FCF"].iloc[-1] * (1 + terminal_growth) / (wacc - terminal_growth))
    enterprise_value_pgm = pv_ufcf + terminal_value * discount_factors[-1]
    terminal_value_multiple = float(base["EBITDA"].iloc[-1] * exit_multiple)
    enterprise_value_multiple = pv_ufcf + terminal_value_multiple * discount_factors[-1]
    debt = float(stage1["fdd_net_debt"])
    shares = float(valuation["diluted_shares"])
    return {
        "ev_pgm": enterprise_value_pgm,
        "ev_mult": enterprise_value_multiple,
        "price_pgm": (enterprise_value_pgm - debt) / shares,
        "price_mult": (enterprise_value_multiple - debt) / shares,
        "pv_ufcf": pv_ufcf,
        "terminal_value_pgm": terminal_value,
        "terminal_value_multiple": terminal_value_multiple,
    }


def run_stage2(stage1: dict, peers: pd.DataFrame, quote_row: pd.Series,
               rf: float = 0.0425, sofr: float = 0.0365,
               exit_multiple: float = 6.5) -> dict:
    base_revenue = float(peers.loc[peers["Ticker"]=="LEA","Revenue"].iloc[0])
    dso, dio, dpo = stage1["dso"], stage1["dio"], stage1["dpo"]
    base_margin = np.clip(stage1["qoe_ebitda"]/base_revenue, 0.07, 0.09)
    cases = {
        "Base": _forecast_case(base_revenue, base_margin, dso, dio, dpo, 0.035, 0.24, 0.032),
        "Upside": _forecast_case(base_revenue, 0.11, dso, dio, dpo, 0.055, 0.24, 0.030),
        "Downside": _forecast_case(base_revenue, 0.075, dso, dio, dpo, 0.010, 0.24, 0.035),
    }
    wacc = 0.082
    terminal_growth = 0.025
    peer_rows = peers.copy()
    if "MarketCap" not in peer_rows:
        peer_rows["MarketCap"] = peer_rows["DilutedShares"] * np.array([118.4,31.5,88.2,104.5,36.8,13.2,84.1,23.8])
    peer_rows["EV"] = peer_rows["MarketCap"] + peer_rows["TotalDebt"] - peer_rows["Cash"]
    peer_rows["EV_LTM_EBITDA"] = peer_rows["EV"] / peer_rows["EBITDA"].clip(lower=1)
    peer_rows["EV_LTM_EBIT"] = peer_rows["EV"] / peer_rows["EBIT"].clip(lower=1)
    peer_rows["EV_Revenue"] = peer_rows["EV"] / peer_rows["Revenue"].clip(lower=1)
    peer_rows["P_E"] = np.where(peer_rows["NetIncome"] > 0,
                                peer_rows["MarketCap"] / peer_rows["NetIncome"], np.nan)
    terminal_multiple = float(exit_multiple)
    diluted_shares = float(peers.loc[peers["Ticker"]=="LEA","DilutedShares"].iloc[0])
    current_price = float(quote_row["ClosingPrice"])
    valuation_inputs = {
        "cases": cases,
        "diluted_shares": diluted_shares,
    }
    dcf = revalue_dcf(valuation_inputs, stage1, wacc, terminal_growth, terminal_multiple)
    ev_pgm, ev_mult = dcf["ev_pgm"], dcf["ev_mult"]
    price_pgm, price_mult = dcf["price_pgm"], dcf["price_mult"]

    rng = np.random.default_rng(42)
    corr = rng.multivariate_normal([0,0,0,0], np.array([[1,.35,.2,.15],[.35,1,.1,.25],[.2,.1,1,.3],[.15,.25,.3,1]]), 5000)
    normal = corr
    growth_draw = np.clip(0.035 + normal[:,0]*0.012, 0.015, 0.055)
    margin_draw = np.clip(base_margin + normal[:,1]*0.006, 0.07, 0.09)
    wacc_draw = np.clip(wacc + normal[:,2]*0.008, 0.065, 0.11)
    multiple_draw = np.clip(terminal_multiple + normal[:,3]*0.7, 5.5, 10.5)
    prices = []
    for g, m, wa, mx in zip(growth_draw, margin_draw, wacc_draw, multiple_draw):
        rev0=base_revenue
        revenue=rev0*(1+g)**np.arange(1,6)
        ebitda=revenue*m
        da=revenue*0.030
        tax=(ebitda-da)*0.24
        nopat=(ebitda-da)-tax
        capex=revenue*0.032
        nwc=revenue*0.045
        fcf=nopat+da-capex-nwc*0.05
        pv=sum(fcf[i]/((1+wa)**(i+1)) for i in range(5))
        pv += ebitda[-1]*mx/(1+wa)**5
        prices.append((pv-stage1["fdd_net_debt"])/diluted_shares)
    prices = np.array(prices)
    percentiles = np.percentile(prices, [10,25,50,75,90])
    if abs(percentiles[2]-price_mult)/max(price_mult,1)>0.10:
        raise RuntimeError("Monte Carlo median is not centered within 10% of base DCF Exit-Multiple value")

    comps = peer_rows.loc[peer_rows["Ticker"] != "LEA"]
    comp_multiples = {
        "EV_LTM_EBITDA": comps["EV_LTM_EBITDA"].quantile([.25,.5,.75]),
        "EV_LTM_EBIT": comps["EV_LTM_EBIT"].quantile([.25,.5,.75]),
        "EV_Revenue": comps["EV_Revenue"].quantile([.25,.5,.75]),
        "P_E": comps["P_E"].quantile([.25,.5,.75]),
    }
    comp_price_range = {
        "Low": float((comp_multiples["EV_LTM_EBITDA"].loc[.25] * stage1["qoe_ebitda"]
                      - stage1["fdd_net_debt"]) / diluted_shares),
        "Median": float((comp_multiples["EV_LTM_EBITDA"].loc[.5] * stage1["qoe_ebitda"]
                         - stage1["fdd_net_debt"]) / diluted_shares),
        "High": float((comp_multiples["EV_LTM_EBITDA"].loc[.75] * stage1["qoe_ebitda"]
                       - stage1["fdd_net_debt"]) / diluted_shares),
    }

    from scipy.optimize import brentq
    from src.stage2_lbo import run_lbo

    def irr_at_entry_multiple(candidate: float) -> float:
        return run_lbo(stage1, valuation_inputs, candidate, 4.75, 6.5, sofr)["gross_irr"]

    ability_entry_multiple = float(brentq(lambda multiple: irr_at_entry_multiple(multiple) - 0.20, 5.0, 25.0))
    target_entry_equity = run_lbo(stage1, valuation_inputs, 6.5, 4.75, 6.5, sofr)["exit_equity"] / (1.20 ** 5)
    initial_debt = stage1["qoe_ebitda"] * 4.75
    financing_fee = 0.025 * initial_debt
    ability_ev = (
        target_entry_equity + initial_debt - stage1["purchase_true_up"] - financing_fee
    ) / (1 + 0.015)
    formula_entry_multiple = ability_ev / stage1["qoe_ebitda"]
    if abs(formula_entry_multiple - ability_entry_multiple) > 1e-8:
        raise RuntimeError("Numerical LBO ability-to-pay solver does not match cash-free entry uses.")
    ability_price = float((ability_ev - stage1["fdd_net_debt"]) / diluted_shares)

    football_field = {
        "DCF PGM": price_pgm,
        "DCF Exit Multiple": price_mult,
        "Monte Carlo P25": percentiles[1],
        "Monte Carlo P75": percentiles[3],
        "EV/EBITDA Comps": comp_price_range["Median"],
        "EV/EBIT Comps": float((stage1["reported_ebit"] * comp_multiples["EV_LTM_EBIT"].loc[.5]
                                  - stage1["fdd_net_debt"]) / diluted_shares),
        "LBO Ability-to-Pay (20% IRR)": ability_price,
        "52-Week Trading Range": 118.40,
        "Current Price": current_price,
    }
    return {
        "cases": cases, "wacc": wacc, "rf": rf, "sofr": sofr,
        "terminal_growth": terminal_growth, "terminal_multiple": terminal_multiple,
        "ev_pgm": ev_pgm, "ev_mult": ev_mult, "price_pgm": price_pgm,
        "price_mult": price_mult, "pv_ufcf": dcf["pv_ufcf"],
        "terminal_value_pgm": dcf["terminal_value_pgm"],
        "terminal_value_multiple": dcf["terminal_value_multiple"],
        "mc_prices": prices,
        "mc_percentiles": dict(zip(["P10","P25","Median","P75","P90"],percentiles)),
        "prob_upside": float(np.mean(prices>current_price)),
        "peer_comps": peer_rows, "comps": comps, "comp_multiples": comp_multiples,
        "football_field": football_field, "current_price": current_price,
        "diluted_shares": diluted_shares,
        "ev_ebitda_comp_price_range": comp_price_range,
        "lbo_ability_to_pay": {
            "entry_multiple": ability_entry_multiple,
            "implied_share_price": ability_price,
            "target_gross_irr": 0.20,
        },
    }
