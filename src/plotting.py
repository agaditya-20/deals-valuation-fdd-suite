"""Publication-grade Matplotlib charts."""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import FIGURES_DIR, MATPLOTLIB_STYLE, PALETTE


def _save(fig, name: str) -> str:
    plt.rcParams.update(MATPLOTLIB_STYLE)
    fig.tight_layout(rect=[0, 0.08, 1, 0.94])
    fig.subplots_adjust(bottom=0.16)
    path = FIGURES_DIR / name
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return str(path)


def generate_charts(stage1: dict, valuation: dict, lbo: dict, stage3: dict) -> list[str]:
    paths=[]
    fig,axs=plt.subplots(1,2,figsize=(14,6))
    labels=["Reported EBITDA"]+list(stage1["qoe_adjustments"].keys())+["QoE EBITDA"]
    vals=[stage1["reported_ebitda"]]+list(stage1["qoe_adjustments"].values())+[stage1["qoe_ebitda"]]
    cum=[vals[0]]
    for v in vals[1:-1]: cum.append(cum[-1]+v)
    cum.append(vals[-1])
    axs[0].bar(labels[:-1],vals[:-1],color=[PALETTE["navy"]]+[PALETTE["emerald"]]*4)
    axs[0].scatter([labels[-1]],[vals[-1]],s=100,color=PALETTE["red"])
    axs[0].set_title("Reported to QoE EBITDA Bridge")
    axs[0].tick_params(axis="x",rotation=25)
    q=stage1["quarterly_nwc"]
    x=np.arange(len(q))
    axs[1].bar(x,q["OperatingNWC"],color=PALETTE["blue"])
    axs[1].axhline(stage1["nwc_peg"],ls="--",color=PALETTE["red"],lw=2,label="LTM NWC Peg")
    axs[1].set_xticks(x,q["Quarter"],rotation=45)
    axs[1].set_title("Operating NWC vs. Peg")
    axs[1].legend()
    paths.append(_save(fig,"stage1_qoe_bridge_and_nwc_peg.png"))

    fig,axs=plt.subplots(1,2,figsize=(14,6))
    years=stage1["altman_z"].index
    axs[0].axhspan(0,1.81,color="#FEE2E2",label="Distress"); axs[0].axhspan(1.81,2.99,color="#FEF3C7",label="Grey"); axs[0].axhspan(2.99,5,color="#DCFCE7",label="Safe")
    axs[0].plot(years,stage1["altman_z"].values,marker="o",lw=2.5,color=PALETTE["navy"])
    axs[0].set_title("Altman Z-Score")
    axs[1].plot(years,stage1["beneish_m"].values,marker="o",label="Beneish M",color=PALETTE["red"])
    axs[1].axhline(-1.78,color=PALETTE["amber"],ls="--",label="Red Flag")
    axs1=axs[1].twinx(); axs1.plot(years,stage1["piotroski_f"].values,marker="o",color=PALETTE["emerald"],label="Piotroski F")
    axs[1].set_title("Beneish M and Piotroski F")
    axs[1].legend(loc="upper left"); axs1.legend(loc="upper right")
    paths.append(_save(fig,"stage1_forensics_dashboard.png"))

    fig,axs=plt.subplots(1,2,figsize=(14,6))
    methods=list(valuation["football_field"].keys())
    mins=[valuation["football_field"][m]*0.9 if m!="52-Week Trading Range" else 85 for m in methods]
    maxs=[valuation["football_field"][m]*1.1 if m!="52-Week Trading Range" else 150 for m in methods]
    axs[0].barh(methods,[maxs[i]-mins[i] for i in range(len(methods))],left=mins,color=PALETTE["sky"])
    axs[0].axvline(valuation["current_price"],color=PALETTE["red"],ls="--",label="Current")
    axs[0].set_title("Valuation Football Field")
    axs[0].legend()
    axs[1].hist(valuation["mc_prices"],bins=50,color=PALETTE["blue"],edgecolor="white")
    for k,c in [("P25",PALETTE["amber"]),("Median",PALETTE["emerald"]),("P75",PALETTE["purple"])]:
        axs[1].axvline(valuation["mc_percentiles"][k],color=c,ls="--",label=k)
    axs[1].axvline(valuation["current_price"],color=PALETTE["red"],ls="-.",label="Current")
    axs[1].set_title("Monte Carlo DCF Fair Value")
    axs[1].legend()
    paths.append(_save(fig,"stage2_valuation_football_field_and_mc.png"))

    fig,axs=plt.subplots(1,2,figsize=(14,6))
    s=lbo["schedule"]
    bottom=np.zeros(len(s))
    for col,c in [("RCF",PALETTE["purple"]),("TLA",PALETTE["blue"]),("TLB",PALETTE["teal"]),("Mezz",PALETTE["amber"])]:
        axs[0].bar(s["Year"],s[col],bottom=bottom,label=col,color=c); bottom+=s[col].values
    ax=axs[0].twinx(); ax.plot(s["Year"],s["NetDebt"]/s["EBITDA"],color=PALETTE["red"],marker="o",label="Net Debt / EBITDA")
    axs[0].set_title("Debt Paydown"); axs[0].set_xticks(s["Year"]); axs[0].legend(loc="upper right")
    b=lbo["bridge"]
    items=["EBITDA Growth","Multiple Expansion","Deleveraging","Fees & Other"]
    vals=[b[i] for i in items]
    axs[1].bar(items,vals,color=[PALETTE["emerald"],PALETTE["sky"],PALETTE["blue"],PALETTE["red"]])
    axs[1].axhline(0,color="black",lw=.8); axs[1].tick_params(axis="x",rotation=20)
    axs[1].set_title("Equity Value Creation Bridge")
    paths.append(_save(fig,"stage2_lbo_deleveraging_and_bridge.png"))

    fig,axs=plt.subplots(1,2,figsize=(14,6))
    names=list(stage3["exits"])
    irr=[stage3["exits"][n]["GrossIRR"] for n in names]
    moic=[stage3["exits"][n]["MOIC"] for n in names]
    x=np.arange(len(names))
    axs[0].bar(x,irr,color=[PALETTE["emerald"],PALETTE["blue"],PALETTE["purple"]])
    axs[0].set_xticks(x,names,rotation=15); axs[0].set_title("Exit Gross IRR")
    for i,v in enumerate(irr): axs[0].text(i,v,f"{v:.1%}",ha="center",va="bottom")
    timing=pd.DataFrame(stage3["timing"])
    axs[1].plot(timing["HoldYear"],timing["GrossIRR"],marker="o",label="Gross IRR",lw=2.5,color=PALETTE["blue"])
    axs[1].plot(timing["HoldYear"],timing["NetLPIRR"],marker="o",label="Net LP IRR",lw=2.5,color=PALETTE["emerald"])
    axs[1].set_xticks(timing["HoldYear"]); axs[1].set_title("Exit Timing Curve"); axs[1].legend()
    paths.append(_save(fig,"stage3_exit_comparison_and_waterfall.png"))
    return paths
