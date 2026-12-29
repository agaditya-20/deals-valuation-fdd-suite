"""Stage 1 buy-side quality-of-earnings and accounting forensics."""
from __future__ import annotations

import numpy as np
import pandas as pd


def _number(value, default: float = 0.0) -> float:
    parsed = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    return default if pd.isna(parsed) else float(parsed)


def _column(frame: pd.DataFrame, name: str, default: float = 0.0) -> pd.Series:
    if name not in frame:
        return pd.Series(default, index=frame.index, dtype=float)
    return pd.to_numeric(frame[name], errors="coerce").fillna(default).astype(float)


def _safe_ratio(numerator: float, denominator: float, default: float = np.nan) -> float:
    if not np.isfinite(numerator) or not np.isfinite(denominator) or denominator == 0:
        return default
    return numerator / denominator


def _peg_value(nwc: pd.Series, quarters: pd.Series, method: str) -> float:
    method = method.lower().replace("-", "_")
    if method == "mean":
        return float(nwc.tail(4).mean())
    if method == "median":
        return float(nwc.tail(4).median())
    if method in ("latest", "latest_quarter"):
        return float(nwc.iloc[-1])
    if method in ("seasonal", "seasonal_mean"):
        qtr = pd.to_datetime(quarters, errors="coerce").dt.quarter
        latest_quarter = qtr.iloc[-1]
        matched = nwc.loc[qtr == latest_quarter]
        return float(matched.mean()) if not matched.empty else float(nwc.tail(4).mean())
    raise ValueError("nwc_peg_method must be 'mean', 'median', 'latest', or 'seasonal'")


def run_stage1(
    annual: pd.DataFrame,
    quarterly: pd.DataFrame,
    *,
    restructuring_credit: float = 0.50,
    include_impairments: bool = True,
    include_sbc: bool = False,
    include_standalone: bool = False,
    standalone_adjustment: float = 0.0,
    nwc_peg_method: str = "mean",
    nwc_collar: float | None = None,
    market_cap: float | None = None,
    rcf_commitment: float = 0.0,
    rcf_drawn: float = 0.0,
) -> dict:
    """Build QoE, NWC, net-debt, liquidity, Altman, Beneish and Piotroski outputs.

    Monetary values are in the same units as the input frames (the SEC pipeline uses $M).
    The symmetric NWC collar is an absolute $M limit on the purchase-price true-up.
    """
    if not 0 <= restructuring_credit <= 1:
        raise ValueError("restructuring_credit must be between 0 and 1")
    if nwc_collar is not None and nwc_collar < 0:
        raise ValueError("nwc_collar cannot be negative")
    if rcf_commitment < 0 or rcf_drawn < 0 or rcf_drawn > rcf_commitment:
        raise ValueError("RCF drawn must be between zero and the non-negative commitment")
    if annual.empty or quarterly.empty:
        raise ValueError("annual and quarterly inputs must not be empty")

    annual = annual.reset_index(drop=True).copy()
    quarterly = quarterly.reset_index(drop=True).copy()
    latest = annual.iloc[-1]
    reported_ebit = _number(latest.get("EBIT"))
    da = _number(latest.get("DA"))
    reported_ebitda = reported_ebit + da
    restructuring = max(_number(latest.get("Restructuring")), 0.0)
    impairment_components = sum(
        max(_number(latest.get(field)), 0.0)
        for field in ("ImpairmentHeldForUse", "ImpairmentDisposed", "OtherAssetImpairment")
    )
    impairment = impairment_components
    if not impairment_components:
        impairment = max(_number(latest.get("Impairment")), 0.0)
    sbc = max(_number(latest.get("SBC")), 0.0)
    restructuring_addback = restructuring * restructuring_credit
    impairment_addback = impairment if include_impairments else 0.0
    sbc_addback = sbc if include_sbc else 0.0
    standalone_addback = standalone_adjustment if include_standalone else 0.0
    qoe_adjustments = {
        "Restructuring Credit": restructuring_addback,
        "Asset / Goodwill Impairments": impairment_addback,
        "Share-Based Compensation": sbc_addback,
        "Non-Recurring Other / M&A": 0.0,
        "Run-Rate Standalone": standalone_addback,
    }
    qoe_ebitda = reported_ebitda + sum(qoe_adjustments.values())

    quarterly["OperatingNWC"] = (
        _column(quarterly, "AR") + _column(quarterly, "Inventory") + _column(quarterly, "Prepaids")
        - _column(quarterly, "AP") - _column(quarterly, "AccruedLiabilities")
        - _column(quarterly, "OtherCurrentLiabilities")
    )
    quarter_labels = quarterly.get("Quarter", pd.Series("", index=quarterly.index)).astype(str)
    nwc_peg = _peg_value(quarterly["OperatingNWC"], quarter_labels, nwc_peg_method)
    ltm_revenue = float(_column(quarterly, "Revenue").tail(4).sum())
    closing_nwc = float(quarterly["OperatingNWC"].iloc[-1])
    uncollared_true_up = closing_nwc - nwc_peg
    true_up = uncollared_true_up
    if nwc_collar is not None:
        true_up = float(np.clip(true_up, -nwc_collar, nwc_collar))

    short_debt = _number(latest.get("ShortTermDebt"))
    long_debt = _number(latest.get("LongTermDebt"))
    face_debt = short_debt + long_debt
    leases = _number(latest.get("LeaseLiability"))
    pension = _number(latest.get("PensionLiability"))
    cash = _number(latest.get("Cash"))
    trapped_cash = 0.02 * ltm_revenue
    standard_net_debt = face_debt - cash
    fdd_net_debt = face_debt + leases + pension + trapped_cash - cash

    revenue = _column(annual, "Revenue")
    ebit = _column(annual, "EBIT")
    assets = _column(annual, "TotalAssets")
    liabilities = _column(annual, "TotalLiabilities")
    equity = _column(annual, "Equity")
    net_income = _column(annual, "NetIncome")
    cfo = _column(annual, "CFO")
    retained = _column(annual, "RetainedEarnings", default=np.nan)
    if retained.isna().all():
        retained = net_income.cumsum()
    else:
        retained = retained.fillna(net_income.cumsum())
    current_assets = _column(annual, "CurrentAssets", default=np.nan)
    current_liabilities = _column(annual, "CurrentLiabilities", default=np.nan)
    fallback_wc = (
        _column(annual, "AR") + _column(annual, "Inventory") + _column(annual, "Prepaids")
        - _column(annual, "AP") - _column(annual, "AccruedLiabilities")
        - _column(annual, "OtherCurrentLiabilities")
    )
    working_capital = (current_assets - current_liabilities).where(
        current_assets.notna() & current_liabilities.notna(), fallback_wc
    )
    market_equity = equity.copy()
    if market_cap is not None and np.isfinite(market_cap) and market_cap > 0:
        market_equity.iloc[-1] = float(market_cap)

    altman_index = annual.get("Fiscal_Year", pd.Series(annual.index, index=annual.index)).to_numpy()
    altman_factors = pd.DataFrame({
        "X1_WorkingCapital_to_Assets": (working_capital / assets.replace(0, np.nan)).to_numpy(),
        "X2_RetainedEarnings_to_Assets": (retained / assets.replace(0, np.nan)).to_numpy(),
        "X3_EBIT_to_Assets": (ebit / assets.replace(0, np.nan)).to_numpy(),
        "X4_MarketEquity_to_Liabilities": (market_equity / liabilities.replace(0, np.nan)).to_numpy(),
        "X5_Revenue_to_Assets": (revenue / assets.replace(0, np.nan)).to_numpy(),
    }, index=altman_index)
    altman = (
        1.2 * altman_factors["X1_WorkingCapital_to_Assets"]
        + 1.4 * altman_factors["X2_RetainedEarnings_to_Assets"]
        + 3.3 * altman_factors["X3_EBIT_to_Assets"]
        + 0.6 * altman_factors["X4_MarketEquity_to_Liabilities"]
        + altman_factors["X5_Revenue_to_Assets"]
    )

    gross_profit = _column(annual, "GrossProfit", default=np.nan)
    sga = _column(annual, "SGA", default=np.nan)
    ppe = _column(annual, "PPENet", default=np.nan)
    depreciation = _column(annual, "DA", default=np.nan)
    debt = _column(annual, "LongTermDebt") + _column(annual, "ShortTermDebt")
    beneish_rows = []
    piotroski_rows = []
    years = annual.get("Fiscal_Year", pd.Series(annual.index, index=annual.index))
    for i in range(1, len(annual)):
        cur, prev = annual.iloc[i], annual.iloc[i - 1]

        cur_ar, prev_ar = _number(cur.get("AR")), _number(prev.get("AR"))
        cur_rev, prev_rev = revenue.iloc[i], revenue.iloc[i - 1]
        dsri = _safe_ratio(_safe_ratio(cur_ar, cur_rev, 1.0),
                           _safe_ratio(prev_ar, prev_rev, 1.0), 1.0)
        cur_gp = gross_profit.iloc[i]
        prev_gp = gross_profit.iloc[i - 1]
        cur_gm = _safe_ratio(cur_gp, cur_rev, np.nan)
        prev_gm = _safe_ratio(prev_gp, prev_rev, np.nan)
        gmi = _safe_ratio(prev_gm, cur_gm, 1.0)
        cur_aqi = 1 - _safe_ratio(current_assets.iloc[i] + ppe.iloc[i], assets.iloc[i], 0.0)
        prev_aqi = 1 - _safe_ratio(current_assets.iloc[i - 1] + ppe.iloc[i - 1],
                                   assets.iloc[i - 1], 0.0)
        aqi = _safe_ratio(cur_aqi, prev_aqi, 1.0)
        sgi = _safe_ratio(cur_rev, prev_rev, 1.0)
        cur_depi = _safe_ratio(depreciation.iloc[i],
                               depreciation.iloc[i] + ppe.iloc[i], np.nan)
        prev_depi = _safe_ratio(depreciation.iloc[i - 1],
                                depreciation.iloc[i - 1] + ppe.iloc[i - 1], np.nan)
        depi = _safe_ratio(prev_depi, cur_depi, 1.0)
        cur_sga_ratio = _safe_ratio(sga.iloc[i], cur_rev, np.nan)
        prev_sga_ratio = _safe_ratio(sga.iloc[i - 1], prev_rev, np.nan)
        sgai = _safe_ratio(cur_sga_ratio, prev_sga_ratio, 1.0)
        tata = _safe_ratio(net_income.iloc[i] - cfo.iloc[i], assets.iloc[i], 0.0)
        cur_lvgi = _safe_ratio(current_liabilities.iloc[i] + debt.iloc[i], assets.iloc[i], np.nan)
        prev_lvgi = _safe_ratio(current_liabilities.iloc[i - 1] + debt.iloc[i - 1],
                                assets.iloc[i - 1], np.nan)
        lvgi = _safe_ratio(cur_lvgi, prev_lvgi, 1.0)
        factors = {
            "DSRI": dsri, "GMI": gmi, "AQI": aqi, "SGI": sgi, "DEPI": depi,
            "SGAI": sgai, "TATA": tata, "LVGI": lvgi,
        }
        beneish_value = (
            -4.84 + 0.920 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi
            + 0.115 * depi - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi
        )
        beneish_rows.append({"Fiscal_Year": years.iloc[i], **factors, "M_Score": beneish_value})

        roa_cur = _safe_ratio(net_income.iloc[i], assets.iloc[i], 0.0)
        roa_prev = _safe_ratio(net_income.iloc[i - 1], assets.iloc[i - 1], 0.0)
        cfo_roa = _safe_ratio(cfo.iloc[i], assets.iloc[i], 0.0)
        leverage_cur = _safe_ratio(debt.iloc[i], assets.iloc[i], 0.0)
        leverage_prev = _safe_ratio(debt.iloc[i - 1], assets.iloc[i - 1], 0.0)
        liquidity_cur = _safe_ratio(current_assets.iloc[i], current_liabilities.iloc[i], 0.0)
        liquidity_prev = _safe_ratio(current_assets.iloc[i - 1], current_liabilities.iloc[i - 1], 0.0)
        fscore = {
            "ROA_Positive": int(roa_cur > 0),
            "ROA_Improvement": int(roa_cur > roa_prev),
            "CFO_Positive": int(cfo_roa > 0),
            "Accrual_Quality": int(cfo.iloc[i] / assets.iloc[i] > roa_cur if assets.iloc[i] else False),
            "Leverage_Decreased": int(leverage_cur < leverage_prev),
            "Liquidity_Improved": int(liquidity_cur > liquidity_prev),
            "No_Share_Dilution": int(_number(cur.get("DilutedShares")) <= _number(prev.get("DilutedShares"))),
            "Gross_Margin_Improved": int(cur_gm > prev_gm if np.isfinite(cur_gm) and np.isfinite(prev_gm) else False),
            "Asset_Turnover_Improved": int(
                _safe_ratio(cur_rev, assets.iloc[i], 0.0)
                > _safe_ratio(prev_rev, assets.iloc[i - 1], 0.0)
            ),
        }
        piotroski_rows.append({"Fiscal_Year": years.iloc[i], **fscore, "F_Score": sum(fscore.values())})

    factor_years = years.iloc[1:].to_list()
    beneish_factors = pd.DataFrame(beneish_rows).set_index("Fiscal_Year") if beneish_rows else pd.DataFrame(index=factor_years)
    piotroski_factors = pd.DataFrame(piotroski_rows).set_index("Fiscal_Year") if piotroski_rows else pd.DataFrame(index=factor_years)
    if "M_Score" not in beneish_factors:
        beneish_factors["M_Score"] = pd.Series(dtype=float)
    if "F_Score" not in piotroski_factors:
        piotroski_factors["F_Score"] = pd.Series(dtype=float)

    latest_cfo = _number(latest.get("CFO"))
    latest_capex = _number(latest.get("Capex"))
    latest_current_assets = _number(latest.get("CurrentAssets"))
    latest_current_liabilities = _number(latest.get("CurrentLiabilities"))
    latest_ar = _number(latest.get("AR"))
    latest_cash = cash
    latest_interest_expense = _number(latest.get("InterestExpense"))
    latest_income_tax_expense = _number(latest.get("IncomeTaxExpense"))
    latest_pretax_income = reported_ebit - latest_interest_expense
    effective_tax_rate = (
        latest_income_tax_expense / latest_pretax_income
        if latest_pretax_income > 0 else 0.24
    )
    effective_tax_rate = float(np.clip(effective_tax_rate, 0.18, 0.28))
    return {
        "reported_ebit": reported_ebit,
        "reported_ebitda": reported_ebitda,
        "qoe_adjustments": qoe_adjustments,
        "qoe_ebitda": qoe_ebitda,
        "restructuring_credit": restructuring_credit,
        "restructuring_expense": restructuring,
        "restructuring_cash_payments": _number(latest.get("RestructuringCashPayments")),
        "impairment_components": impairment_components,
        "sbc_addback_enabled": include_sbc,
        "standalone_addback_enabled": include_standalone,
        "cash_conversion": _safe_ratio(latest_cfo, qoe_ebitda, 0.0),
        "fcf_conversion": _safe_ratio(qoe_ebitda - latest_capex, qoe_ebitda, 0.0),
        "adjustment_intensity": _safe_ratio(sum(qoe_adjustments.values()), reported_ebitda, 0.0),
        "quarterly_nwc": quarterly,
        "nwc_peg_method": nwc_peg_method,
        "nwc_peg": nwc_peg,
        "nwc_peg_uncollared": nwc_peg,
        "nwc_collar": nwc_collar,
        "nwc_pct_revenue": _safe_ratio(nwc_peg, ltm_revenue, 0.0),
        "peak_nwc": float(quarterly["OperatingNWC"].max()),
        "trough_nwc": float(quarterly["OperatingNWC"].min()),
        "closing_nwc": closing_nwc,
        "uncollared_purchase_true_up": uncollared_true_up,
        "purchase_true_up": true_up,
        "purchase_true_up_collared": nwc_collar is not None and true_up != uncollared_true_up,
        "seasonal_nwc": quarterly.assign(
            FiscalQuarter=pd.to_datetime(quarter_labels, errors="coerce").dt.quarter
        ).groupby("FiscalQuarter", dropna=True)["OperatingNWC"].mean(),
        "nwc_seasonality_range": float(quarterly["OperatingNWC"].max() - quarterly["OperatingNWC"].min()),
        "nwc_seasonality_pct_peg": _safe_ratio(
            float(quarterly["OperatingNWC"].max() - quarterly["OperatingNWC"].min()), nwc_peg, 0.0
        ),
        "dso": _safe_ratio(365 * _column(quarterly, "AR").tail(4).mean(), ltm_revenue, 0.0),
        "dio": _safe_ratio(365 * _column(quarterly, "Inventory").tail(4).mean(), ltm_revenue, 0.0),
        "dpo": _safe_ratio(365 * _column(quarterly, "AP").tail(4).mean(), ltm_revenue, 0.0),
        "cash": cash,
        "trapped_cash": trapped_cash,
        "face_debt": face_debt,
        "lease_liability": leases,
        "pension_liability": pension,
        "standard_net_debt": standard_net_debt,
        "fdd_net_debt": fdd_net_debt,
        "current_assets": latest_current_assets,
        "current_liabilities": latest_current_liabilities,
        "working_capital": latest_current_assets - latest_current_liabilities,
        "current_ratio": _safe_ratio(latest_current_assets, latest_current_liabilities, 0.0),
        "quick_ratio": _safe_ratio(latest_cash + latest_ar, latest_current_liabilities, 0.0),
        "cash_to_current_liabilities": _safe_ratio(latest_cash, latest_current_liabilities, 0.0),
        "interest_expense": latest_interest_expense,
        "income_tax_expense": latest_income_tax_expense,
        "pretax_income": latest_pretax_income,
        "effective_tax_rate": effective_tax_rate,
        "ppenet": _number(latest.get("PPENet")),
        "total_assets": _number(latest.get("TotalAssets")),
        "total_liabilities": _number(latest.get("TotalLiabilities")),
        "equity": _number(latest.get("Equity")),
        "rcf_commitment": float(rcf_commitment),
        "rcf_drawn": float(rcf_drawn),
        "rcf_available": float(rcf_commitment - rcf_drawn),
        "liquidity_including_rcf": float(latest_cash + rcf_commitment - rcf_drawn),
        "altman_factors": altman_factors,
        "altman_z": altman,
        "beneish_factors": beneish_factors,
        "beneish_m": beneish_factors["M_Score"],
        "piotroski_factors": piotroski_factors,
        "piotroski_f": piotroski_factors["F_Score"],
        "sloan_accrual": _safe_ratio(
            _number(latest.get("NetIncome")) - latest_cfo, _number(latest.get("TotalAssets")), 0.0
        ),
    }
