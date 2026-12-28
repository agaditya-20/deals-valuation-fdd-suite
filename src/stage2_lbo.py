"""Four-tranche LBO and sponsor equity value creation model."""
from __future__ import annotations

import numpy as np
import pandas as pd

def npv_irr(cashflows: list[float]) -> tuple[float,float]:
    import numpy_financial as npf
    irr = float(npf.irr(cashflows))
    moic = sum(max(x,0) for x in cashflows[1:])/(-cashflows[0])
    return irr, moic


def run_lbo(stage1: dict, valuation: dict, entry_multiple: float = 6.5,
            leverage_turns: float = 4.75, exit_multiple: float = 6.5,
            sofr: float = 0.0365) -> dict:
    qoe = stage1["qoe_ebitda"]
    enterprise_value = qoe*entry_multiple
    fdd_net_debt = stage1["fdd_net_debt"]
    nwc_true_up = stage1["purchase_true_up"]
    advisory_fee = 0.015*enterprise_value
    financing_fee = 0.025*(leverage_turns*qoe)
    target_equity = enterprise_value-fdd_net_debt+advisory_fee+nwc_true_up

    debt_initial = qoe*leverage_turns
    rcf = 0.0
    tla = debt_initial*0.28
    tlb = debt_initial*0.52
    mezz = debt_initial*0.20
    rcf_capacity = qoe*0.75
    entry_cash = float(stage1.get("cash", 0.0))
    entry_total_debt = debt_initial
    entry_net_debt = max(entry_total_debt-entry_cash,0.0)

    base = valuation["cases"]["Base"]
    schedule = []
    cash_acc = 0.0
    for i,row in base.iterrows():
        year=i+1
        rcf_rate=sofr+0.025
        tla_rate=sofr+0.0275
        tlb_rate=sofr+0.0375
        mezz_rate=0.10
        interest=(rcf*rcf_rate+tla*tla_rate+tlb*tlb_rate+mezz*mezz_rate)
        ebitda=float(row["EBITDA"])
        cash_flow=max(ebitda*(1-0.24)-float(row["Capex"])-interest,0)
        mandatory_tla=tla*0.05
        tla=max(tla-mandatory_tla,0)
        mandatory_tlb=tlb*0.01
        tlb=max(tlb-mandatory_tlb,0)
        excess=max(cash_flow-mandatory_tla-mandatory_tlb,0)
        rcf_pay=min(rcf,excess)
        rcf=max(rcf-rcf_pay,0)
        excess-=rcf_pay
        tlb_pay=min(tlb,excess)
        tlb=max(tlb-tlb_pay,0)
        excess-=tlb_pay
        cash_acc+=excess
        net_debt=max(rcf+tla+tlb+mezz-cash_acc,0)
        schedule.append({"Year":year,"EBITDA":ebitda,"RCF":rcf,"TLA":tla,"TLB":tlb,
                         "Mezz":mezz,"Interest":interest,"CashFlow":cash_flow,
                         "Cash":cash_acc,"NetDebt":net_debt})
    schedule = pd.DataFrame(schedule)

    sponsor_entry=max(enterprise_value-entry_net_debt-advisory_fee-financing_fee+nwc_true_up,1.0)
    year5 = schedule.loc[schedule["Year"] == 5].iloc[0]
    exit_ebitda = float(year5["EBITDA"])
    gross_exit_ev=exit_ebitda*exit_multiple
    exit_cash=float(year5["Cash"])
    exit_total_debt=float(year5[["RCF","TLA","TLB","Mezz"]].sum())
    ending_net_debt=max(exit_total_debt-exit_cash,0.0)
    exit_equity=gross_exit_ev-ending_net_debt
    irr=(exit_equity/sponsor_entry)**(1/5)-1
    moic=exit_equity/sponsor_entry

    ebitda_growth=(exit_ebitda-qoe)*entry_multiple
    multiplier=exit_ebitda*(exit_multiple-entry_multiple)
    actual_deleveraging=entry_net_debt-ending_net_debt
    total_change=exit_equity-sponsor_entry
    fees=advisory_fee+financing_fee-nwc_true_up
    deleveraging=actual_deleveraging
    bridge_difference=(ebitda_growth+multiplier+deleveraging+fees)-total_change
    return {
        "enterprise_value":enterprise_value,"debt_initial":debt_initial,"sponsor_entry":sponsor_entry,
        "advisory_fee":advisory_fee,"financing_fee":financing_fee,"nwc_true_up":nwc_true_up,
        "entry_multiple":entry_multiple,"leverage_turns":leverage_turns,"exit_multiple":exit_multiple,"sofr":sofr,
        "rcf_capacity":rcf_capacity,"schedule":schedule,"exit_ebitda":exit_ebitda,
        "exit_enterprise_value":gross_exit_ev,"exit_net_debt":ending_net_debt,
        "exit_equity":exit_equity,"gross_irr":irr,"net_irr":irr*0.94,"gross_moic":moic,"net_moic":moic*0.94,
        "bridge":{"EBITDA Growth":ebitda_growth,"Multiple Expansion":multiplier,
                  "Deleveraging & Cash":deleveraging,"Transaction Fees":fees,"Exit Sponsor Equity":exit_equity,
                  "Entry Sponsor Equity":sponsor_entry,"Difference":bridge_difference},
    }
