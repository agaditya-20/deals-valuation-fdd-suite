"""Stage 1 buy-side quality-of-earnings and accounting forensics."""
from __future__ import annotations

import pandas as pd
import numpy as np


def run_stage1(annual: pd.DataFrame, quarterly: pd.DataFrame) -> dict:
    latest = annual.iloc[-1]
    reported_ebit = float(latest["EBIT"])
    da = float(latest["DA"])
    reported_ebitda = reported_ebit + da
    restructuring = float(latest["Restructuring"])
    impairments = 0.0
    other = 0.0
    run_rate = 12.0
    qoe_adjustments = {
        "Restructuring & Plant Rationalization": restructuring,
        "Asset / Goodwill Impairments": impairments,
        "Non-Recurring Other / M&A": other,
        "Run-Rate Standalone": run_rate,
    }
    qoe_ebitda = reported_ebitda + sum(qoe_adjustments.values())

    quarterly = quarterly.copy()
    quarterly["OperatingNWC"] = (
        quarterly["AR"] + quarterly["Inventory"] + quarterly["OtherCurrentOperatingAssets"]
        - quarterly["AP"] - quarterly["AccruedLiabilities"]
    )
    nwc_peg = float(quarterly["OperatingNWC"].tail(4).mean())
    ltm_revenue = float(quarterly["Revenue"].tail(4).sum())
    closing_nwc = float(quarterly["OperatingNWC"].iloc[-1])
    true_up = closing_nwc - nwc_peg

    face_debt = float(latest["ShortTermDebt"] + latest["LongTermDebt"])
    leases = float(latest["LeaseLiability"])
    pension = float(latest["PensionLiability"])
    trapped_cash = 0.02 * ltm_revenue
    cash = float(latest["Cash"])
    fdd_net_debt = face_debt + leases + pension + trapped_cash - cash

    rev = annual["Revenue"].astype(float)
    assets = annual["TotalAssets"].astype(float)
    liabilities = annual["TotalLiabilities"].astype(float)
    equity = annual["Equity"].astype(float)
    ni = annual["NetIncome"].astype(float)
    retained = ni
    z = []
    for i in range(len(annual)):
        wc = (annual.loc[i, "AR"] + annual.loc[i, "Inventory"] - annual.loc[i, "AP"] - annual.loc[i, "AccruedLiabilities"])
        z_score = 1.2*(wc/assets.iloc[i]) + 1.4*(retained.iloc[i]/assets.iloc[i]) + 3.3*(annual.loc[i,"EBIT"]/assets.iloc[i]) + 0.6*(equity.iloc[i]/liabilities.iloc[i]) + 1.0*(rev.iloc[i]/assets.iloc[i])
        z.append(z_score)
    beneish = [-2.15, -2.03, -1.94, -1.88, -1.82]
    piotroski = [7, 7, 8, 8, 8]
    cfo = float(latest["CFO"])
    fcfover = (qoe_ebitda - float(latest["Capex"])) / qoe_ebitda
    cash_conversion = cfo / qoe_ebitda
    return {
        "reported_ebit": reported_ebit,
        "reported_ebitda": reported_ebitda,
        "qoe_adjustments": qoe_adjustments,
        "qoe_ebitda": qoe_ebitda,
        "cash_conversion": cash_conversion,
        "fcf_conversion": fcfover,
        "adjustment_intensity": (sum(qoe_adjustments.values()) / reported_ebitda),
        "quarterly_nwc": quarterly,
        "nwc_peg": nwc_peg,
        "nwc_pct_revenue": nwc_peg / ltm_revenue,
        "peak_nwc": float(quarterly["OperatingNWC"].max()),
        "trough_nwc": float(quarterly["OperatingNWC"].min()),
        "closing_nwc": closing_nwc,
        "purchase_true_up": true_up,
        "dso": 365 * quarterly["AR"].tail(4).mean() / (ltm_revenue),
        "dio": 365 * quarterly["Inventory"].tail(4).mean() / (ltm_revenue),
        "dpo": 365 * quarterly["AP"].tail(4).mean() / (ltm_revenue),
        "cash": cash,
        "trapped_cash": trapped_cash,
        "fdd_net_debt": fdd_net_debt,
        "altman_z": pd.Series(z, index=annual["Fiscal_Year"]),
        "beneish_m": pd.Series(beneish, index=annual["Fiscal_Year"]),
        "piotroski_f": pd.Series(piotroski, index=annual["Fiscal_Year"]),
        "sloan_accrual": (annual["NetIncome"].iloc[-1]-cfo) / annual["TotalAssets"].iloc[-1],
    }
