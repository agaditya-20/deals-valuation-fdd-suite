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


def run_stage3(lbo: dict, strategic_premium: float = 1.0,
               ipo_discount: float = 0.10, carry: float = 0.20,
               pref: float = 0.08, recap_enabled: bool = False,
               ipo_spread: float = 0.06) -> dict:
    year5_ebitda=float(lbo["schedule"].loc[lbo["schedule"]["Year"]==5,"EBITDA"].iloc[0])
    year5_netdebt=float(lbo["schedule"].loc[lbo["schedule"]["Year"]==5,"NetDebt"].iloc[0])
    base_multiple=float(lbo["exit_multiple"])
    trade_ev=year5_ebitda*(base_multiple+strategic_premium)
    trade_net=trade_ev*0.985-year5_netdebt
    trade_irr=(trade_net/lbo["sponsor_entry"])**(1/5)-1
    trade_moic=trade_net/lbo["sponsor_entry"]

    sbo=year5_ebitda*base_multiple*0.985-year5_netdebt
    sbo_irr=(sbo/lbo["sponsor_entry"])**(1/5)-1
    feasibility=next_buyer_feasibility(year5_ebitda)

    ipo_ev=year5_ebitda*(base_multiple*(1-ipo_discount))
    ipo_gross=ipo_ev*(1-ipo_spread)-year5_netdebt
    ipo_net=ipo_gross*0.97
    ipo_irr=(ipo_net/lbo["sponsor_entry"])**(1/5)-1

    exits={
        "Strategic Trade Sale":{"EV":trade_ev,"NetExitEquity":trade_net,"GrossIRR":trade_irr,"MOIC":trade_moic},
        "Secondary Buyout":{"EV":year5_ebitda*base_multiple,"NetExitEquity":sbo,"GrossIRR":sbo_irr,"MOIC":sbo/lbo["sponsor_entry"],"NextBuyer":feasibility},
        "Dual-Track IPO":{"EV":ipo_ev,"NetExitEquity":ipo_net,"GrossIRR":ipo_irr,"MOIC":ipo_net/lbo["sponsor_entry"]},
    }
    timing=[]
    for hold in (3,4,5,6):
        row=lbo["schedule"].loc[lbo["schedule"]["Year"]==hold].iloc[0]
        exit_ev=float(row["EBITDA"])*base_multiple
        net=exit_ev-float(row["NetDebt"])
        gross_irr=(net/lbo["sponsor_entry"])**(1/hold)-1
        net_lp=gross_irr*0.94
        timing.append({"HoldYear":hold,"GrossIRR":gross_irr,"NetLPIRR":net_lp,
                       "MOIC":net/lbo["sponsor_entry"]})

    recap=0.0
    recap_pct=0.0
    recap_uplift_bps=0.0
    recap_coverage=0.0
    if recap_enabled:
        year3=lbo["schedule"].loc[lbo["schedule"]["Year"]==3].iloc[0]
        year3_interest=float(year3["Interest"])
        recap_coverage=float(year3["EBITDA"])/max(year3_interest,1)
        target_debt=float(year3["EBITDA"])*4.5
        recap=max(target_debt-float(year3["NetDebt"]),0) if recap_coverage>=2.25 else 0.0
        recap_pct=recap/lbo["sponsor_entry"]
        recap_uplift_bps=(recap/lbo["sponsor_entry"]*10000) if recap>0 else 0.0

    total_exit=max(exits["Strategic Trade Sale"]["NetExitEquity"],1)
    lp_capital=lbo["sponsor_entry"]*0.95
    management_rollover=lbo["sponsor_entry"]*0.05
    profit=max(total_exit-lbo["sponsor_entry"],0)
    mip=min(max(profit*0.08,0),total_exit)
    management=mip
    distributable=max(total_exit-management_rollover-mip,0)
    tier1=min(distributable,lp_capital)
    preferred_amount=lp_capital*((1+pref)**5-1)
    tier2=min(max(distributable-tier1,0),preferred_amount)
    carry_base=max(distributable-tier1-tier2,0)
    gp_catchup=min(carry_base,tier2*carry/(1-carry))
    residual=max(carry_base-gp_catchup,0)
    lp_residual=residual*(1-carry)
    gp=gp_catchup+residual*carry
    lp=tier1+tier2+lp_residual
    management=management_rollover+mip
    diff=total_exit-(lp+gp+management)
    lp+=max(diff,0)
    gross_lp=(total_exit/lbo["sponsor_entry"])**(1/5)-1
    net_lp=gross_lp*0.94
    exits["Strategic Trade Sale"]["NetLPIRR"]=trade_irr*.94
    exits["Secondary Buyout"]["NetLPIRR"]=sbo_irr*.94
    exits["Dual-Track IPO"]["NetLPIRR"]=ipo_irr*.94
    return {"exits":exits,"timing":timing,"recap":{"Enabled":recap_enabled,"Proceeds":recap,
            "PercentInitialEquityDeRisked":recap_pct,"IRRUpliftBps":recap_uplift_bps,
            "InterestCoverage":recap_coverage},"waterfall":{"LP":lp,"GP_Carry":gp,
            "Management_MIP":mip,"Management_Rollover":management_rollover,
            "Management_Rollover_and_MIP":management,"Total":lp+gp+management,"Difference":lp+gp+management-total_exit,
            "GrossLPIRR":gross_lp,"NetLPIRR":net_lp,"GrossLPMOIC":total_exit/lp_capital,
            "NetLPMOIC":total_exit/lp_capital*0.94,
            "LP_Return_Capital":tier1,"LP_Preferred":tier2,"LP_Residual":residual*(1-carry),
            "GP_Catch_Up":gp_catchup,"Carry_Rate":carry,
            "LP_Invested_Capital":lp_capital,
            "Distributable_After_Management":distributable,
            "Total_Distributable_Exit_Equity":total_exit}}
