"""Stage 2 three-statement forecast, WACC, DCF, Monte Carlo and trading comps."""
from __future__ import annotations

import numpy as np
import pandas as pd


def _forecast_case(base_revenue: float, ebitda_margin: float, dso: float, dio: float,
                   dpo: float, growth: float, tax_rate: float, capex_pct: float,
                   debt_start: float = 1800.0, sofr: float = 0.0365,
                   ramp_bps: float = 0.0, stage1: dict | None = None,
                   prepaids_pct_revenue: float = 0.0,
                   accrued_liabilities_pct_revenue: float = 0.0) -> pd.DataFrame:
    """Build an integrated six-year operating forecast and balance sheet."""
    years = np.arange(1, 7)
    revenue = base_revenue * (1 + growth) ** years
    margin_by_year = ebitda_margin + ramp_bps * np.arange(1, 7)
    ebitda = revenue * margin_by_year
    da_pct = (
        float(stage1["reported_ebitda"] - stage1["reported_ebit"]) / base_revenue
        if stage1 is not None and base_revenue > 0
        else 0.030
    )
    da = revenue * da_pct
    ebit = ebitda - da
    capex = revenue * capex_pct
    accounts_receivable = revenue * dso / 365
    inventory = revenue * dio / 365
    prepaids = revenue * prepaids_pct_revenue
    accounts_payable = revenue * dpo / 365
    accrued_liabilities = revenue * accrued_liabilities_pct_revenue
    nwc = accounts_receivable + inventory + prepaids - accounts_payable - accrued_liabilities
    starting_ar = base_revenue * dso / 365
    starting_inventory = base_revenue * dio / 365
    starting_prepaids = base_revenue * prepaids_pct_revenue
    starting_ap = base_revenue * dpo / 365
    starting_accrued_liabilities = base_revenue * accrued_liabilities_pct_revenue
    starting_nwc = (
        starting_ar + starting_inventory + starting_prepaids
        - starting_ap - starting_accrued_liabilities
    )
    delta_nwc = np.diff(np.r_[starting_nwc, nwc])
    ppe = np.empty(6)
    cash = np.empty(6)
    debt = np.empty(6)
    cfo = np.empty(6)
    cfi = -capex
    cff = np.empty(6)
    principal_repayments = np.empty(6)
    interest = np.empty(6)
    taxes = np.empty(6)
    net_income = np.empty(6)
    equity = np.empty(6)
    other_operating_liabilities = max(base_revenue * 0.14 - starting_ap, 0.0)
    if stage1 is not None:
        starting_ppe = float(stage1["ppenet"])
        starting_cash = float(stage1["cash"])
        starting_equity = float(stage1["equity"])
        debt_start = float(stage1["face_debt"] + stage1["lease_liability"])
        other_assets = max(
            float(stage1["total_assets"])
            - starting_cash
            - stage1["closing_nwc"]
            - starting_ppe,
            0.0,
        )
        other_operating_liabilities = max(
            float(stage1["total_liabilities"])
            - debt_start
            - stage1["closing_nwc"] * 0.0,
            0.0,
        )
    else:
        starting_ppe = base_revenue * 0.30
        starting_cash = 0.0
        starting_equity = (
            starting_nwc + starting_ppe - debt_start - other_operating_liabilities
        )
        other_assets = 0.0
    if stage1 is not None:
        starting_nwc = float(stage1["closing_nwc"])
        delta_nwc = np.diff(np.r_[starting_nwc, nwc])
    previous_ppe = starting_ppe
    previous_cash = starting_cash
    previous_debt = debt_start
    previous_equity = starting_equity
    ufcf_tax = np.maximum(ebit, 0) * tax_rate
    ufcf = ebit - ufcf_tax + da - capex - delta_nwc

    for index in range(6):
        interest[index] = previous_debt * (sofr + 0.0325)
        taxes[index] = max(ebit[index] - interest[index], 0.0) * tax_rate
        net_income[index] = ebit[index] - interest[index] - taxes[index]
        ppe[index] = previous_ppe + capex[index] - da[index]
        cfo[index] = net_income[index] + da[index] - delta_nwc[index]
        cash_from_operations = cfo[index] + cfi[index]
        principal_repayment = min(previous_debt, 250.0, max(cash_from_operations, 0.0))
        principal_repayments[index] = principal_repayment
        cff[index] = -principal_repayment
        debt[index] = previous_debt - principal_repayment
        cash[index] = previous_cash + cash_from_operations - principal_repayment
        equity[index] = previous_equity + net_income[index]
        previous_ppe = ppe[index]
        previous_cash = cash[index]
        previous_debt = debt[index]
        previous_equity = equity[index]

    assets = cash + nwc + ppe + other_assets
    liabilities = debt + other_operating_liabilities
    frame = pd.DataFrame({
        "Year": years, "Revenue": revenue, "EBITDA": ebitda, "DA": da, "EBIT": ebit,
        "Interest": interest, "Tax": ufcf_tax, "CashTaxes": taxes, "NetIncome": net_income,
        "NOPAT": ebit - ufcf_tax, "Capex": capex, "AccountsReceivable": accounts_receivable,
        "Inventory": inventory, "Prepaids": prepaids, "AccountsPayable": accounts_payable,
        "AccruedLiabilities": accrued_liabilities,
        "OtherOperatingLiabilities": other_operating_liabilities,
        "NWC": nwc, "DeltaNWC": delta_nwc, "CFO": cfo, "CFI": cfi, "CFF": cff,
        "DebtRepayment": principal_repayments,
        "UFCF": ufcf, "FCF": ufcf, "Cash": cash, "Debt": debt, "PP&E": ppe,
        "Assets": assets, "Liabilities": liabilities, "Equity": equity,
    })
    frame["BS_Check"] = frame["Assets"] - (frame["Liabilities"] + frame["Equity"])
    return frame


def revalue_dcf(valuation: dict, stage1: dict, wacc: float, terminal_growth: float,
                exit_multiple: float, net_debt: float | None = None) -> dict[str, float]:
    base = valuation["cases"]["Base"].iloc[:5]
    if wacc <= terminal_growth:
        raise ValueError("WACC must exceed terminal growth.")
    discount_factors = (1 + wacc) ** -np.arange(1, len(base) + 1)
    pv_ufcf = float(np.sum(base["UFCF"].to_numpy() * discount_factors))
    terminal_value = float(base["UFCF"].iloc[-1] * (1 + terminal_growth) / (wacc - terminal_growth))
    enterprise_value_pgm = pv_ufcf + terminal_value * discount_factors[-1]
    terminal_value_multiple = float(base["EBITDA"].iloc[-1] * exit_multiple)
    enterprise_value_multiple = pv_ufcf + terminal_value_multiple * discount_factors[-1]
    debt = float(stage1["fdd_net_debt"] if net_debt is None else net_debt)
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


def _dynamic_wacc(rf: float, sofr: float, tax_rate: float,
                  target_debt: float, market_cap: float,
                  unlevered_beta: float = 0.90, equity_risk_premium: float = 0.050,
                  interest_coverage: float = 0.0) -> dict[str, float]:
    debt_to_equity = max(target_debt, 0.0) / max(market_cap, 1.0)
    levered_beta = unlevered_beta * (1 + (1 - tax_rate) * debt_to_equity)
    cost_of_equity = rf + levered_beta * equity_risk_premium
    coverage = float(interest_coverage)
    if coverage > 8.5:
        debt_spread = 0.0075
    elif coverage >= 6.5:
        debt_spread = 0.0125
    elif coverage >= 5.5:
        debt_spread = 0.0150
    elif coverage >= 4.25:
        debt_spread = 0.0175
    elif coverage >= 3.0:
        debt_spread = 0.0225
    elif coverage >= 2.0:
        debt_spread = 0.0325
    else:
        debt_spread = 0.0450
    cost_of_debt = rf + debt_spread
    total_capital = max(market_cap + target_debt, 1.0)
    wacc = (
        market_cap / total_capital * cost_of_equity
        + target_debt / total_capital * cost_of_debt * (1 - tax_rate)
    )
    return {
        "wacc": float(wacc), "levered_beta": float(levered_beta),
        "unlevered_beta": float(unlevered_beta), "cost_of_equity": float(cost_of_equity),
        "cost_of_debt": float(cost_of_debt), "debt_to_equity": float(debt_to_equity),
        "equity_risk_premium": float(equity_risk_premium),
        "interest_coverage": float(coverage),
    }


def _historical_beta(ticker: str) -> float | None:
    try:
        from src.market_data import fetch_historical_beta
        value = fetch_historical_beta(ticker=ticker, benchmark="SPY", refresh=False)
        return value if np.isfinite(value) else None
    except Exception:
        return None


def run_stage2(stage1: dict, peers: pd.DataFrame, quote_row: pd.Series,
               rf: float = 0.0425, sofr: float = 0.0365,
               exit_multiple: float = 6.5) -> dict:
    peer_rows = peers.copy()
    target_rows = peer_rows.loc[peer_rows["Ticker"] == "LEA"]
    if target_rows.empty:
        raise ValueError("Peer data must include LEA.")
    target = target_rows.iloc[0]
    diluted_shares = float(target["DilutedShares"])
    current_price = float(quote_row["ClosingPrice"])
    fifty_two_week_low = float(quote_row["52WeekLow"])
    fifty_two_week_high = float(quote_row["52WeekHigh"])
    if "MarketCap" not in peer_rows:
        if "MarketPrice" in peer_rows:
            market_price = peer_rows["MarketPrice"]
        elif "ClosingPrice" in peer_rows:
            market_price = peer_rows["ClosingPrice"]
        else:
            market_price = pd.Series(np.nan, index=peer_rows.index)
        peer_rows["MarketCap"] = peer_rows["DilutedShares"] * market_price
    missing_market_cap = peer_rows["MarketCap"].isna()
    if missing_market_cap.any():
        if "MarketPrice" in peer_rows:
            fallback_market_price = peer_rows["MarketPrice"]
        elif "ClosingPrice" in peer_rows:
            fallback_market_price = peer_rows["ClosingPrice"]
        else:
            fallback_market_price = peer_rows["Ticker"].map({
                "LEA": 118.4, "ADNT": 31.5, "APTV": 88.2, "ALV": 104.5,
                "BWA": 36.8, "DAN": 13.2, "VC": 84.1, "GNTX": 23.8,
            })
        peer_rows.loc[missing_market_cap, "MarketCap"] = (
            peer_rows.loc[missing_market_cap, "DilutedShares"]
            * fallback_market_price.loc[missing_market_cap]
        )
    target_market_cap = float(target.get("MarketCap", diluted_shares * current_price))
    if not np.isfinite(target_market_cap) or target_market_cap <= 0:
        target_market_cap = diluted_shares * current_price
    target_debt = float(target.get("TotalDebt", 0.0))
    target_cash = float(target.get("Cash", 0.0))
    tax_rate = float(stage1.get("effective_tax_rate", 0.24))
    coverage = (
        stage1["reported_ebit"] / stage1["interest_expense"]
        if stage1.get("interest_expense", 0.0) > 0
        else 99.0
    )
    peer_betas = []
    for _, peer in peer_rows.loc[peer_rows["Ticker"] != "LEA"].iterrows():
        levered_beta = _historical_beta(str(peer["Ticker"]))
        if levered_beta is not None:
            peer_debt = float(peer.get("TotalDebt", 0.0))
            peer_market_cap = float(peer.get("MarketCap", 1.0))
            debt_to_equity = peer_debt / max(peer_market_cap, 1.0)
            peer_betas.append(
                levered_beta / (1 + (1 - tax_rate) * debt_to_equity)
            )
    unlevered_beta = (
        float(np.median(peer_betas))
        if peer_betas else 0.90
    )
    wacc_inputs = _dynamic_wacc(
        rf, sofr, tax_rate, target_debt, target_market_cap,
        unlevered_beta=unlevered_beta,
        equity_risk_premium=0.050,
        interest_coverage=float(coverage),
    )
    direct_beta = _historical_beta("LEA")
    wacc_inputs["direct_ols_beta"] = direct_beta if direct_beta is not None else np.nan
    wacc = wacc_inputs["wacc"]
    terminal_growth = 0.025

    base_revenue = float(target["Revenue"])
    dso, dio, dpo = stage1["dso"], stage1["dio"], stage1["dpo"]
    latest_nwc = stage1["quarterly_nwc"].iloc[-1]
    prepaids_pct_revenue = float(latest_nwc["Prepaids"]) / base_revenue
    accrued_liabilities_pct_revenue = float(latest_nwc["AccruedLiabilities"]) / base_revenue
    base_margin = float(stage1["qoe_ebitda"] / base_revenue)
    cases = {
        "Base": _forecast_case(base_revenue, base_margin, dso, dio, dpo, 0.035,
                               tax_rate, 0.032, target_debt, sofr, 0.0020, stage1,
                               prepaids_pct_revenue, accrued_liabilities_pct_revenue),
        "Upside": _forecast_case(base_revenue, base_margin, dso, dio, dpo, 0.055,
                                 tax_rate, 0.030, target_debt, sofr, 0.0045, stage1,
                                 prepaids_pct_revenue, accrued_liabilities_pct_revenue),
        "Downside": _forecast_case(base_revenue, base_margin, dso, dio, dpo, 0.010,
                                   tax_rate, 0.035, target_debt, sofr, -0.0010, stage1,
                                   prepaids_pct_revenue, accrued_liabilities_pct_revenue),
    }
    if "MarketCap" not in peer_rows:
        peer_rows["MarketCap"] = peer_rows["DilutedShares"] * np.array(
            [118.4, 31.5, 88.2, 104.5, 36.8, 13.2, 84.1, 23.8]
        )
    peer_rows["EV"] = peer_rows["MarketCap"] + peer_rows["TotalDebt"] - peer_rows["Cash"]
    peer_rows["EV_LTM_EBITDA"] = peer_rows["EV"] / peer_rows["EBITDA"].clip(lower=1)
    peer_rows["EV_LTM_EBIT"] = peer_rows["EV"] / peer_rows["EBIT"].clip(lower=1)
    peer_rows["EV_Revenue"] = peer_rows["EV"] / peer_rows["Revenue"].clip(lower=1)
    peer_rows["P_E"] = np.where(peer_rows["NetIncome"] > 0,
                                peer_rows["MarketCap"] / peer_rows["NetIncome"], np.nan)

    valuation_inputs = {"cases": cases, "diluted_shares": diluted_shares}
    terminal_multiple = float(exit_multiple)
    dcf = revalue_dcf(valuation_inputs, stage1, wacc, terminal_growth, terminal_multiple)
    ev_pgm, ev_mult = dcf["ev_pgm"], dcf["ev_mult"]
    price_pgm, price_mult = dcf["price_pgm"], dcf["price_mult"]

    rng = np.random.default_rng(42)
    correlated_draws = rng.multivariate_normal(
        [0, 0, 0, 0],
        np.array([[1, .35, .2, .15], [.35, 1, .1, .25],
                  [.2, .1, 1, .3], [.15, .25, .3, 1]]),
        5000,
    )
    growth_draw = np.clip(0.035 + correlated_draws[:, 0] * 0.012, 0.015, 0.055)
    margin_draw = np.clip(base_margin + correlated_draws[:, 1] * 0.006, 0.05, 0.12)
    wacc_draw = np.clip(wacc + correlated_draws[:, 2] * 0.008, 0.065, 0.11)
    multiple_draw = np.clip(terminal_multiple + correlated_draws[:, 3] * 0.7, 5.5, 10.5)
    prices = np.empty(len(growth_draw))
    for index, (growth, margin, draw_wacc, multiple) in enumerate(
        zip(growth_draw, margin_draw, wacc_draw, multiple_draw)
    ):
        forecast = _forecast_case(base_revenue, margin, dso, dio, dpo, growth,
                                  tax_rate, 0.032, target_debt, sofr, 0.0020, stage1,
                                  prepaids_pct_revenue,
                                  accrued_liabilities_pct_revenue).iloc[:5]
        discount_factors = (1 + draw_wacc) ** -np.arange(1, 6)
        pv = float(np.sum(forecast["UFCF"].to_numpy() * discount_factors))
        terminal = float(forecast["EBITDA"].iloc[-1] * multiple * discount_factors[-1])
        prices[index] = (pv + terminal - stage1["fdd_net_debt"]) / diluted_shares
    percentiles = np.percentile(prices, [10, 25, 50, 75, 90])

    comps = peer_rows.loc[peer_rows["Ticker"] != "LEA"]
    comp_multiples = {
        "EV_LTM_EBITDA": comps["EV_LTM_EBITDA"].quantile([.25, .5, .75]),
        "EV_LTM_EBIT": comps["EV_LTM_EBIT"].quantile([.25, .5, .75]),
        "EV_Revenue": comps["EV_Revenue"].quantile([.25, .5, .75]),
        "P_E": comps["P_E"].quantile([.25, .5, .75]),
    }

    def comp_price_range(net_debt: float) -> dict[str, float]:
        return {
            label: float((comp_multiples["EV_LTM_EBITDA"].loc[quantile] * stage1["qoe_ebitda"]
                          - net_debt) / diluted_shares)
            for label, quantile in (("Low", .25), ("Median", .5), ("High", .75))
        }

    fdd_comp_price_range = comp_price_range(float(stage1["fdd_net_debt"]))
    standard_net_debt = target_debt - target_cash
    standard_comp_price_range = comp_price_range(standard_net_debt)

    from scipy.optimize import brentq
    from src.stage2_lbo import run_lbo

    def irr_at_entry_multiple(candidate: float) -> float:
        return run_lbo(
            stage1, valuation_inputs, candidate, 4.75, 6.5, sofr,
            _include_sensitivities=False,
        )["gross_irr"]

    ability_lower_bound = max(
        0.1,
        (
            4.75 * stage1["qoe_ebitda"]
            - stage1["purchase_true_up"]
            - 0.025 * 4.75 * stage1["qoe_ebitda"]
        ) / (1.015 * stage1["qoe_ebitda"]) + 1e-6,
    )
    ability_entry_multiple = float(
        brentq(lambda multiple: irr_at_entry_multiple(multiple) - 0.20,
               ability_lower_bound, 25.0)
    )
    target_entry_lbo = run_lbo(
        stage1, valuation_inputs, 6.5, 4.75, 6.5, sofr,
        _include_sensitivities=False,
    )
    target_entry_equity = target_entry_lbo["exit_equity"] / (1.20 ** 5)
    initial_debt = target_entry_lbo["debt_initial"]
    ability_ev = (
        target_entry_equity + initial_debt - stage1["purchase_true_up"]
        - target_entry_lbo["financing_fee"]
    ) / (1 + target_entry_lbo["advisory_fee_rate"])
    formula_entry_multiple = ability_ev / stage1["qoe_ebitda"]
    if abs(formula_entry_multiple - ability_entry_multiple) > 1e-8:
        raise RuntimeError("Analytical and numerical LBO ability-to-pay values do not reconcile.")
    ability_price = float((ability_ev - stage1["fdd_net_debt"]) / diluted_shares)

    football_field = {
        "DCF PGM": price_pgm,
        "DCF Exit Multiple": price_mult,
        "Monte Carlo P25": percentiles[1],
        "Monte Carlo P75": percentiles[3],
        "EV/EBITDA Comps": fdd_comp_price_range["Median"],
        "EV/EBIT Comps": float((stage1["reported_ebit"] * comp_multiples["EV_LTM_EBIT"].loc[.5]
                                - stage1["fdd_net_debt"]) / diluted_shares),
        "LBO Ability-to-Pay (20% IRR)": ability_price,
        "52-Week Trading Range": (fifty_two_week_low + fifty_two_week_high) / 2,
        "Current Price": current_price,
    }
    return {
        "cases": cases, "wacc": wacc, "rf": rf, "sofr": sofr, **wacc_inputs,
        "terminal_growth": terminal_growth, "terminal_multiple": terminal_multiple,
        "ev_pgm": ev_pgm, "ev_mult": ev_mult, "price_pgm": price_pgm,
        "price_mult": price_mult, "pv_ufcf": dcf["pv_ufcf"],
        "terminal_value_pgm": dcf["terminal_value_pgm"],
        "terminal_value_multiple": dcf["terminal_value_multiple"],
        "mc_prices": prices,
        "mc_percentiles": dict(zip(["P10", "P25", "Median", "P75", "P90"], percentiles)),
        "prob_upside": float(np.mean(prices > current_price)),
        "peer_comps": peer_rows, "comps": comps, "comp_multiples": comp_multiples,
        "football_field": football_field, "current_price": current_price,
        "fifty_two_week_low": fifty_two_week_low,
        "fifty_two_week_high": fifty_two_week_high,
        "diluted_shares": diluted_shares,
        "ev_ebitda_comp_price_range": fdd_comp_price_range,
        "fdd_net_debt": float(stage1["fdd_net_debt"]),
        "standard_net_debt": float(standard_net_debt),
        "standard_net_debt_comp_price_range": standard_comp_price_range,
        "lbo_ability_to_pay": {
            "entry_multiple": ability_entry_multiple,
            "entry_enterprise_value": ability_ev,
            "implied_share_price": ability_price,
            "target_gross_irr": 0.20,
        },
    }
