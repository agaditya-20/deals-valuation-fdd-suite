"""Institutional 300-DPI Matplotlib chart set."""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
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
    fig, axs = plt.subplots(1, 2, figsize=(14,6))
    labels=["Reported EBITDA"]+list(stage1["qoe_adjustments"].keys())+["QoE-Adjusted EBITDA"]
    adjustments=list(stage1["qoe_adjustments"].values())
    current=stage1["reported_ebitda"]
    heights=[stage1["reported_ebitda"]]+adjustments+[stage1["qoe_ebitda"]]
    axs[0].bar(labels[0],heights[0],color=PALETTE["navy"])
    cumulative=current
    starts=[0]
    for i,a in enumerate(adjustments):
        start=cumulative if a>=0 else cumulative+a
        axs[0].bar(labels[i+1],abs(a),bottom=start,color=PALETTE["emerald"] if a>=0 else PALETTE["red"])
        adjustment_label = f"+${a:,.0f}M" if a >= 0 else f"-${abs(a):,.0f}M"
        if abs(a) < 1e-8:
            axs[0].text(i+1, 8, "$0M", ha="center", va="bottom",
                        fontsize=8, color=PALETTE["gray"])
        elif 0 < a < 35:
            axs[0].text(i+1, start + abs(a) + 18, adjustment_label, ha="center",
                        va="bottom", fontsize=9, color=PALETTE["navy"], fontweight="bold")
        else:
            axs[0].text(i+1,start+(abs(a)/2),adjustment_label,ha="center",va="center",fontsize=9,
                        color="white",fontweight="bold")
        cumulative+=a
        starts.append(start)
    axs[0].bar(labels[-1],stage1["qoe_ebitda"],color=PALETTE["blue"])
    axs[0].text(len(labels)-1,stage1["qoe_ebitda"],f"${stage1['qoe_ebitda']:,.0f}",ha="center",va="bottom",fontweight="bold")
    axs[0].set_ylabel("EBITDA ($M)")
    axs[0].set_title("True QoE EBITDA Waterfall")
    axs[0].tick_params(axis="x",rotation=25)
    axs[0].set_ylim(top=max(stage1["reported_ebitda"], stage1["qoe_ebitda"]) * 1.12)
    q=stage1["quarterly_nwc"]
    x=np.arange(len(q))
    axs[1].bar(x,q["OperatingNWC"],color=PALETTE["blue"])
    nwc_peg = stage1["nwc_peg"]
    for x_value, value in zip(x, q["OperatingNWC"]):
        if abs(value - nwc_peg) <= 80:
            label_y = value + 42 if value >= nwc_peg else value - 42
            vertical = "bottom" if value >= nwc_peg else "top"
        else:
            label_y = value + 28
            vertical = "bottom"
        axs[1].text(x_value, label_y, f"${value:,.0f}", ha="center", va=vertical,
                    color=PALETTE["navy"], fontsize=8,
                    bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.85, "pad": 1})
    axs[1].axhline(nwc_peg,ls="--",lw=2,color=PALETTE["red"],label=f"NWC Peg: ${nwc_peg:,.0f}M")
    axs[1].set_xticks(x,q["Quarter"],rotation=45)
    axs[1].set_ylabel("Operating NWC ($M)")
    nwc_max=float(q["OperatingNWC"].max())
    axs[1].set_ylim(top=max(nwc_max,stage1["nwc_peg"])*1.22)
    axs[1].set_title("SEC 8-Quarter Operating NWC")
    axs[1].legend(loc="upper left")
    paths.append(_save(fig,"stage1_qoe_bridge_and_nwc_peg.png"))

    fig, axs=plt.subplots(1,2,figsize=(14,6))
    years=stage1["altman_z"].index.astype(int)
    axs[0].axhspan(2.99,5.0,color="#DCFCE7",alpha=.8)
    axs[0].axhspan(1.81,2.99,color="#FEF3C7",alpha=.8)
    axs[0].axhspan(-1,1.81,color="#FEE2E2",alpha=.8)
    axs[0].text(years[-1],4.55,"Safe > 2.99",ha="right",fontweight="bold")
    axs[0].text(years[-1],2.55,"Grey 1.81–2.99",ha="right",fontweight="bold")
    axs[0].text(years[-1],1.20,"Distress < 1.81",ha="right",fontweight="bold")
    axs[0].plot(years,stage1["altman_z"].values,marker="o",lw=2.5,color=PALETTE["navy"])
    for x0,y in zip(years,stage1["altman_z"].values): axs[0].text(x0,y,f"{y:.2f}",ha="center",va="bottom")
    axs[0].set_xticks(years); axs[0].set_ylabel("Altman Z-Score")
    axs[0].set_title("Altman Z-Score")
    forensic_years=stage1["beneish_m"].index.astype(int)
    axs[1].plot(forensic_years,stage1["beneish_m"].values,marker="o",lw=2.2,color=PALETTE["red"],label="Beneish M-Score")
    axs[1].axhline(-1.78,ls="--",color=PALETTE["amber"],label="Red Flag -1.78")
    axr=axs[1].twinx()
    axr.plot(forensic_years,stage1["piotroski_f"].values,marker="o",lw=2.2,color=PALETTE["emerald"],label="Piotroski F-Score")
    axr.set_ylim(0,9); axr.set_yticks(range(0,10,1)); axr.set_ylabel("Piotroski F-Score (0–9)")
    axs[1].set_xticks(forensic_years); axs[1].set_ylabel("Beneish M-Score")
    axs[1].set_title("Beneish M and Piotroski F")
    lines,labels=axs[1].get_legend_handles_labels(); lines2,labels2=axr.get_legend_handles_labels()
    axs[1].legend(lines+lines2,labels+labels2,bbox_to_anchor=(0.5,1.12),loc="lower center",ncol=3)
    paths.append(_save(fig,"stage1_forensics_dashboard.png"))

    fig, axs=plt.subplots(1,3,figsize=(18,6))
    f=valuation["football_field"]
    comp_low = valuation["ev_ebitda_comp_price_range"]["Low"]
    comp_high = valuation["ev_ebitda_comp_price_range"]["High"]
    ability = valuation["lbo_ability_to_pay"]["implied_share_price"]
    methods=["DCF PGM","DCF Exit Multiple","Monte Carlo DCF (P25–P75)",
             f"EV/EBITDA Comps (${comp_low:,.0f}–${comp_high:,.0f})",
             "LBO Ability-to-Pay (20% IRR)","52-Week Trading Range"]
    low=[f["DCF PGM"]*.95,f["DCF Exit Multiple"]*.95,valuation["mc_percentiles"]["P25"],
         comp_low,ability,valuation["fifty_two_week_low"]]
    high=[f["DCF PGM"]*1.05,f["DCF Exit Multiple"]*1.05,valuation["mc_percentiles"]["P75"],
          comp_high,ability,valuation["fifty_two_week_high"]]
    y=np.arange(len(methods))
    widths=np.array(high)-np.array(low)
    colors=[PALETTE["navy"],PALETTE["blue"],PALETTE["purple"],PALETTE["emerald"],PALETTE["amber"],PALETTE["gray"]]
    axs[0].barh(y,widths,left=low,color=colors)
    axs[0].plot(
        ability, y[4], marker="D", markersize=7, markeredgewidth=1.5,
        color=PALETTE["amber"], markeredgecolor=PALETTE["navy"],
    )
    axs[0].set_yticks(y,methods)
    axs[0].axvline(valuation["current_price"],ls="--",color=PALETTE["red"],lw=2,label=f"Current: ${valuation['current_price']:,.2f}")
    for i,(lo,hi) in enumerate(zip(low,high)):
        if i == 4:
            text = f"${lo:,.2f}"
        elif i == 5:
            text = f"${lo:,.2f}–${hi:,.2f}"
        elif i in (0, 1):
            text = f"${lo:,.2f}–${hi:,.2f}"
        else:
            text = f"${lo:,.0f}–${hi:,.0f}"
        axs[0].text(hi+3,i,text,ha="left",va="center",color=PALETTE["navy"],fontsize=8,fontweight="bold",parse_math=False)
    axs[0].set_xlabel("Implied Share Price ($/share)")
    axs[0].set_title("Valuation Football Field")
    axs[0].set_xlim(left=0, right=max(high)+78)
    axs[0].legend(loc="lower right")
    vals=valuation["mc_prices"]
    axs[1].hist(vals,bins=50,color=PALETTE["blue"],edgecolor="white")
    pct=valuation["mc_percentiles"]
    for k,color in [("P25",PALETTE["amber"]),("Median",PALETTE["emerald"]),("P75",PALETTE["purple"])]:
        axs[1].axvline(pct[k],ls="--",lw=2,color=color,label=f"{k}: ${pct[k]:,.2f}")
    axs[1].axvline(valuation["current_price"],ls="-.",lw=2,color=PALETTE["red"],label=f"Current: ${valuation['current_price']:,.2f}")
    axs[1].set_xlabel("Implied Fair Value ($/share)")
    axs[1].set_ylabel("Simulated Draws")
    axs[1].set_title(f"Monte Carlo DCF — Upside Prob: {valuation['prob_upside']:.1%}")
    axs[1].legend(loc="upper right")
    sensitivity = lbo["sensitivity_matrices"]["Entry Multiple x Exit Multiple - IRR"]
    heatmap = axs[2].imshow(
        sensitivity.to_numpy(dtype=float) * 100, cmap="RdYlGn", aspect="auto",
        origin="lower",
    )
    for row_index in range(sensitivity.shape[0]):
        for column_index in range(sensitivity.shape[1]):
            value = float(sensitivity.iloc[row_index, column_index])
            red, green, blue, _ = heatmap.cmap(heatmap.norm(value * 100))
            luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
            axs[2].text(
                column_index, row_index, f"{value:.1%}", ha="center", va="center",
                color="#12324A" if luminance > 0.55 else "white", fontsize=8,
            )
    axs[2].set_xticks(
        np.arange(len(sensitivity.columns)),
        [f"{value:.1f}x" for value in sensitivity.columns],
    )
    axs[2].set_yticks(
        np.arange(len(sensitivity.index)),
        [f"{value:.2f}x" for value in sensitivity.index],
    )
    axs[2].set_xlabel("Exit Multiple")
    axs[2].set_ylabel("Entry Multiple")
    axs[2].set_title("LBO Gross IRR Sensitivity")
    fig.colorbar(heatmap, ax=axs[2], label="Gross IRR (%)")
    paths.append(_save(fig,"stage2_valuation_football_field_and_mc.png"))

    fig, axs=plt.subplots(1,2,figsize=(14,6))
    s=lbo["schedule"]
    x=s["Year"].astype(int)
    bottom=np.zeros(len(s))
    for col,color in [("TLA",PALETTE["blue"]),("TLB",PALETTE["teal"]),("Mezz",PALETTE["amber"])]:
        bars=axs[0].bar(x,s[col],bottom=bottom,label=col,color=color)
        bottom+=s[col].values
    if "RCF" in s and s["RCF"].max()>0:
        axs[0].bar(x,s["RCF"],bottom=bottom,label="RCF",color=PALETTE["purple"])
    axr=axs[0].twinx()
    axr.plot(x,s["NetDebt"]/s["EBITDA"].replace(0,np.nan),color=PALETTE["red"],marker="o",lw=2,label="Net Debt / EBITDA")
    axs[0].set_xticks(x); axs[0].set_xlabel("Hold Year"); axs[0].set_ylabel("Total Debt ($M)")
    axr.set_ylabel("Net Debt / EBITDA (x)")
    axs[0].set_title("Debt Paydown")
    lines,labels=axs[0].get_legend_handles_labels(); lines2,labels2=axr.get_legend_handles_labels()
    axr.legend(lines+lines2,labels+labels2,loc="upper right")
    bridge=lbo["bridge"]
    names=["EBITDA Growth","Multiple Expansion","Deleveraging & Cash",
           "NWC True-Up Credit","Transaction Fees"]
    vals=[bridge[n] for n in names]
    bars=axs[1].bar(names,vals,color=[
        PALETTE["emerald"],PALETTE["sky"],PALETTE["blue"],PALETTE["teal"],PALETTE["red"],
    ])
    axs[1].bar_label(bars,labels=[f"${v:+,.0f}" for v in vals],padding=4)
    axs[1].axhline(0,color="black",lw=.8)
    axs[1].tick_params(axis="x",rotation=20)
    axs[1].set_ylabel("Sponsor Equity Change ($M)")
    axs[1].set_title("Exact Sponsor Equity Value Creation Bridge")
    paths.append(_save(fig,"stage2_lbo_deleveraging_and_bridge.png"))

    fig,axs=plt.subplots(1,3,figsize=(17,6))
    names=list(stage3["exits"])
    gross=[stage3["exits"][n]["GrossIRR"]*100 for n in names]
    net=[stage3["exits"][n]["NetLPIRR"]*100 for n in names]
    x=np.arange(len(names)); width=.35
    axs[0].bar(x-width/2,gross,width,label="Gross IRR",color=PALETTE["blue"])
    axs[0].bar(x+width/2,net,width,label="Net LP IRR",color=PALETTE["emerald"])
    axs[0].set_xticks(x,names,rotation=15); axs[0].yaxis.set_major_formatter(mtick.PercentFormatter(100))
    axs[0].set_ylim(top=max(gross+net)*1.18)
    axs[0].set_ylabel("IRR (%)"); axs[0].set_title("3-Path Exit Comparison")
    for i,n in enumerate(names):
        moic=stage3["exits"][n]["MOIC"]
        axs[0].text(i,gross[i],f"{gross[i]:.1f}%\n{moic:.2f}x",ha="center",va="bottom")
    axs[0].legend()
    timing=pd.DataFrame(stage3["timing"])
    axs[1].plot(timing["HoldYear"],timing["GrossIRR"]*100,marker="o",lw=2.5,label="Gross IRR")
    axs[1].plot(timing["HoldYear"],timing["NetLPIRR"]*100,marker="o",lw=2.5,label="Net LP IRR")
    axs[1].set_xticks([3,4,5,6]); axs[1].yaxis.set_major_formatter(mtick.PercentFormatter(100))
    axs[1].set_xlabel("Hold Year"); axs[1].set_ylabel("IRR (%)")
    axs[1].set_title("Optimal Exit Timing"); axs[1].legend()
    wf=stage3["waterfall"]
    recap_context = "with dividend recap" if stage3["recap"]["Enabled"] else "without dividend recap"
    exit_path = "Strategic Trade Sale"
    exit_date = stage3["exits"][exit_path]["ExitDate"]
    total = float(wf["Total_Distributable_Exit_Equity"])
    allocations = [
        ("LP Return of Capital", float(wf["LP_Return_Capital"])),
        ("LP Preferred", float(wf["LP_Preferred"])),
        ("LP Residual", float(wf["LP_Residual"])),
        ("GP Carry", float(wf["GP_Carry"])),
        ("Management Rollover & MIP", float(wf["Management_Rollover_and_MIP"])),
    ]
    remaining = total
    waterfall_bottoms = [0.0]
    waterfall_heights = [total]
    for _, amount in allocations:
        amount = min(max(amount, 0.0), remaining)
        waterfall_bottoms.append(remaining - amount)
        waterfall_heights.append(amount)
        remaining -= amount
    waterfall_bottoms.append(0.0)
    waterfall_heights.append(max(remaining, 0.0))
    waterfall_colors = [
        PALETTE["navy"], PALETTE["blue"], PALETTE["sky"], PALETTE["teal"],
        PALETTE["purple"], PALETTE["amber"], PALETTE["emerald"],
    ]
    waterfall_names = ["Total Exit Proceeds"] + [name for name, _ in allocations] + ["Unallocated"]
    axs[2].clear()
    axs[2].bar(
        np.arange(len(waterfall_names)),
        waterfall_heights,
        bottom=waterfall_bottoms,
        color=waterfall_colors,
    )
    axs[2].text(
        0, total + total * 0.012, f"${total:,.0f}", ha="center", va="bottom",
        fontsize=8, color=PALETTE["navy"], fontweight="bold",
    )
    for index, (bottom, height) in enumerate(zip(waterfall_bottoms, waterfall_heights)):
        if index == 0:
            continue
        if height > total * 0.055:
            label_y = bottom + height / 2
            vertical = "center"
        else:
            label_y = bottom + height + total * 0.012
            vertical = "bottom"
        axs[2].text(
            index, label_y, f"${height:,.0f}", ha="center", va=vertical,
            fontsize=8, color=PALETTE["navy"], fontweight="bold",
        )
    axs[2].set_xticks(
        np.arange(len(waterfall_names)), waterfall_names, rotation=25, ha="right",
    )
    axs[2].set_ylabel("Distributable Proceeds ($M)")
    axs[2].set_ylim(0, max(total, 1.0) * 1.14)
    axs[2].set_title(
        f"Year-5 {exit_path} · {exit_date} · {recap_context}\n"
        f"Conservation check: ${wf['Difference']:,.3f}M"
    )
    axs[2].axhline(0, color="black", linewidth=0.8)
    paths.append(_save(fig,"stage3_exit_comparison_and_waterfall.png"))
    return paths
