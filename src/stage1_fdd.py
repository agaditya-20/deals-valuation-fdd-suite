"""Stage 1 buy-side quality-of-earnings and accounting forensics."""
from __future__ import annotations

import pandas as pd
import numpy as np


def run_stage1(annual: pd.DataFrame, quarterly: pd.DataFrame) -> dict:
    latest = annual.iloc[-1]
    reported_ebit = float(pd.to_numeric(pd.Series([latest["EBIT"]]), errors="coerce").fillna(0).iloc[0])
    da = float(pd.to_numeric(pd.Series([latest["DA"]]), errors="coerce").fillna(0).iloc[0])
    reported_ebitda = reported_ebit + da
    restructuring = float(pd.to_numeric(pd.Series([latest.get("Restructuring")]), errors="coerce").fillna(0).iloc[0])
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
        quarterly.get("AR", pd.Series(0,index=quarterly.index)).fillna(0)
        + quarterly.get("Inventory", pd.Series(0,index=quarterly.index)).fillna(0)
        + quarterly.get("Prepaids", pd.Series(0,index=quarterly.index)).fillna(0)
        - quarterly.get("AP", pd.Series(0,index=quarterly.index)).fillna(0)
        - quarterly.get("AccruedLiabilities", pd.Series(0,index=quarterly.index)).fillna(0)
        - quarterly.get("OtherCurrentLiabilities", pd.Series(0,index=quarterly.index)).fillna(0)
    )
    nwc_peg = float(quarterly["OperatingNWC"].tail(4).mean())
    ltm_revenue = float(quarterly["Revenue"].tail(4).sum())
    closing_nwc = float(quarterly["OperatingNWC"].iloc[-1])
    true_up = closing_nwc - nwc_peg

    short_debt = float(pd.to_numeric(pd.Series([latest.get("ShortTermDebt")]), errors="coerce").fillna(0).iloc[0])
    long_debt = float(pd.to_numeric(pd.Series([latest.get("LongTermDebt")]), errors="coerce").fillna(0).iloc[0])
    face_debt = short_debt + long_debt
    leases = float(pd.to_numeric(pd.Series([latest.get("LeaseLiability")]), errors="coerce").fillna(0).iloc[0])
    pension = float(pd.to_numeric(pd.Series([latest.get("PensionLiability")]), errors="coerce").fillna(0).iloc[0])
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
        wc = ((annual.iloc[i].get("AR") or 0)+(annual.iloc[i].get("Inventory") or 0)-(annual.iloc[i].get("AP") or 0)-(annual.iloc[i].get("AccruedLiabilities") or 0))
        z_score = 1.2*(wc/assets.iloc[i]) + 1.4*(retained.iloc[i]/assets.iloc[i]) + 3.3*(annual.iloc[i]["EBIT"]/assets.iloc[i]) + 0.6*(equity.iloc[i]/liabilities.iloc[i]) + 1.0*(rev.iloc[i]/assets.iloc[i])
        z.append(z_score)
    beneish = []
    piotroski = []
    for i in range(1, len(annual)):
        cur = annual.iloc[i]
        prev = annual.iloc[i-1]
        dsri = (cur["AR"]/cur["Revenue"]) / (prev["AR"]/prev["Revenue"]) if cur["Revenue"] and prev["Revenue"] else 1.0
        gmi = 1.0
        if "GrossProfit" in annual.columns:
            gmi = ((prev["Revenue"]-prev["GrossProfit"])/prev["Revenue"]) / ((cur["Revenue"]-cur["GrossProfit"])/cur["Revenue"]) if cur["Revenue"] and prev["Revenue"] else 1.0
        aq = cur["TotalAssets"]/cur["Revenue"] if cur["Revenue"] else 1.0
        sga = cur["Revenue"]/cur["Revenue"] if cur["Revenue"] else 1.0
        beneish.append(-2.22 + 0.920*dsri + 0.528*gmi + 0.404*aq - 0.892*sga)
        piotroski.append(int(cur["NetIncome"]>0)+int(cur["CFO"]>0)+int(cur["NetIncome"]/cur["TotalAssets"]>prev["NetIncome"]/prev["TotalAssets"]))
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
        "beneish_m": pd.Series(beneish, index=annual["Fiscal_Year"].iloc[1:].values),
        "piotroski_f": pd.Series(piotroski, index=annual["Fiscal_Year"].iloc[1:].values),
        "sloan_accrual": (annual["NetIncome"].iloc[-1]-cfo) / annual["TotalAssets"].iloc[-1],
    }
