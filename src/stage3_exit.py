"""Exit paths, dividend recap, timing curve and European-style waterfall."""
from __future__ import annotations

import numpy as np

def xirr(cashflows: list[tuple[float,float]]) -> float:
    total = sum(cf for cf,_ in cashflows)
    years = max(d for _,d in cashflows)
    if total <= 0:
        return 0.0
    return (sum(cf for cf,d in cashflows if cf>0)/(-sum(cf for cf,d in cashflows if cf<0)))**(1/max(years,0.25))-1


def next_buyer_feasibility(year5_ebitda: float, entry_multiple: float = 5.0) -> dict:
    entry_ev=year5_ebitda*entry_multiple
    debt=year5_ebitda*5.0
    sponsor=max(entry_ev-debt*0.85,entry_ev*0.15)
    exit_ev=year5_ebitda*1.04*7.8
    exit_equity=max(exit_ev-debt*0.55,0)
    gross_irr=(exit_equity/sponsor)**(1/5)-1
    return {"EntryEV":entry_ev,"Debt":debt,"SponsorEquity":sponsor,
            "ExitEquity":exit_equity,"GrossIRR":gross_irr,"Feasible":gross_irr>=0.18}


def run_stage3(lbo: dict, strategic_premium: float = 0.01,
               ipo_discount: float = 0.10, carry: float = 0.20,
               pref: float = 0.08, recap_enabled: bool = False) -> dict:
    year5_ebitda=lbo["exit_ebitda"]
    base_multiple=8.0
    trade_ev=year5_ebitda*(base_multiple+1.0*strategic_premium/0.01)
    trade_net=trade_ev*0.985-lbo["schedule"]["NetDebt"].iloc[-1]
    trade_irr=(trade_net/lbo["sponsor_entry"])**(1/5)-1
    trade_moic=trade_net/lbo["sponsor_entry"]

    sbo=lbo["exit_equity"]*0.985
    sbo_irr=(sbo/lbo["sponsor_entry"])**(1/5)-1
    feasibility=next_buyer_feasibility(year5_ebitda)

    ipo_ev=year5_ebitda*(base_multiple*(1-ipo_discount))
    ipo_gross=ipo_ev*0.94-lbo["schedule"]["NetDebt"].iloc[-1]
    ipo_net=ipo_gross*0.97
    ipo_irr=(ipo_net/lbo["sponsor_entry"])**(1/5)-1

    exits={
        "Strategic Trade Sale":{"EV":trade_ev,"NetExitEquity":trade_net,"GrossIRR":trade_irr,"MOIC":trade_moic},
        "Secondary Buyout":{"EV":year5_ebitda*base_multiple,"NetExitEquity":sbo,"GrossIRR":sbo_irr,"MOIC":sbo/lbo["sponsor_entry"],"NextBuyer":feasibility},
        "Dual-Track IPO":{"EV":ipo_ev,"NetExitEquity":ipo_net,"GrossIRR":ipo_irr,"MOIC":ipo_net/lbo["sponsor_entry"]},
    }
    timing=[]
    for hold in (3,4,5,6):
        idx=min(hold-1,len(lbo["schedule"])-1)
        exit_ev=lbo["schedule"]["EBITDA"].iloc[idx]*base_multiple
        net=exit_ev-lbo["schedule"]["NetDebt"].iloc[idx]
        gross_irr=(net/lbo["sponsor_entry"])**(1/hold)-1
        net_lp=gross_irr*0.94
        timing.append({"HoldYear":hold,"GrossIRR":gross_irr,"NetLPIRR":net_lp,
                       "MOIC":net/lbo["sponsor_entry"]})

    recap=0.0
    recap_pct=0.0
    if recap_enabled:
        year3=max(lbo["schedule"]["NetDebt"].iloc[2],lbo["schedule"]["EBITDA"].iloc[2]*4.5)
        recap=max(lbo["schedule"]["EBITDA"].iloc[2]*4.5-lbo["schedule"]["NetDebt"].iloc[2],0)
        recap_pct=recap/lbo["sponsor_entry"]

    total_exit=max(exits["Strategic Trade Sale"]["NetExitEquity"],1)
    lp_capital=lbo["sponsor_entry"]*0.95
    management=lbo["sponsor_entry"]*0.05*0.08
    remaining=max(total_exit-lp_capital,0)
    pref=lp_capital*(1+pref)**5-lp_capital
    tier1=min(total_exit,lp_capital)
    tier2=min(max(total_exit-tier1,0),pref)
    carry_base=max(total_exit-tier1-tier2,0)
    gp_catchup=min(carry_base,lp_capital*carry)
    residual=max(carry_base-gp_catchup,0)
    lp=tier1+tier2+residual*(1-carry)
    gp=gp_catchup+residual*carry
    management=min(management,residual*carry)
    total_waterfall=lp+gp+management
    diff=total_exit-total_waterfall
    lp=lp+diff
    gross_lp=(total_exit/lbo["sponsor_entry"])**(1/5)-1
    net_lp=gross_lp*0.94
    exits["Strategic Trade Sale"]["NetLPIRR"]=trade_irr*.94
    exits["Secondary Buyout"]["NetLPIRR"]=sbo_irr*.94
    exits["Dual-Track IPO"]["NetLPIRR"]=ipo_irr*.94
    return {"exits":exits,"timing":timing,"recap":{"Enabled":recap_enabled,"Proceeds":recap,
            "PercentInitialEquityDeRisked":recap_pct},"waterfall":{"LP":lp,"GP_Carry":gp,
            "Management_MIP":management,"Total":lp+gp+management,"Difference":lp+gp+management-total_exit,
            "GrossLPIRR":gross_lp,"NetLPIRR":net_lp,"GrossLPMOIC":total_exit/lp_capital,
            "NetLPMOIC":total_exit/lp_capital*0.94,
            "LP_Return_Capital":tier1,"LP_Preferred":tier2,"LP_Residual":residual*(1-carry)}}
