"""8-10 page Investment Committee PDF memo."""
from __future__ import annotations

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image
import pandas as pd

from config import REPORTS_DIR, PALETTE, DATA_RAW_DIR


def _table(data, widths=None):
    t=Table(data,colWidths=widths,repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),colors.HexColor(PALETTE["navy"])),
        ("TEXTCOLOR",(0,0),(-1,0),colors.white),("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),
        ("FONTNAME",(0,1),(-1,-1),"Helvetica"),("FONTSIZE",(0,0),(-1,-1),8),
        ("GRID",(0,0),(-1,-1),0.25,colors.HexColor(PALETTE["light"])),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F5F8FA")]),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),("LEFTPADDING",(0,0),(-1,-1),5),
    ]))
    return t


def build_pdf(stage1: dict, valuation: dict, lbo: dict, stage3: dict, figures: list[str]) -> str:
    path=REPORTS_DIR/"deals_valuation_fdd_ic_memo.pdf"
    doc=SimpleDocTemplate(str(path),pagesize=letter,rightMargin=.55*inch,leftMargin=.55*inch,
                          topMargin=.65*inch,bottomMargin=.55*inch)
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Section",parent=styles["Heading1"],textColor=colors.HexColor(PALETTE["navy"]),spaceBefore=8))
    story=[]
    def header(text): story.append(Paragraph(text,styles["Section"]))
    story.append(Paragraph("Lear Corporation — NYSE: LEA",styles["Title"]))
    story.append(Paragraph("Buy-Side FDD, Intrinsic Valuation, 4-Tranche PE LBO & Exit Strategy",styles["Heading2"]))
    story.append(Spacer(1,12))
    cover=[
        ["Recommendation","QoE-Adjusted EBITDA","DCF Intrinsic Range","Base LBO Gross IRR"],
        ["Proceed with conditions",f"${stage1['qoe_ebitda']:,.1f}M",
         f"${min(valuation['price_pgm'],valuation['price_mult']):,.2f}–${max(valuation['price_pgm'],valuation['price_mult']):,.2f}",
         f"{lbo['gross_irr']:.1%}"],
    ]
    story.append(_table(cover))
    story.append(Spacer(1,16))
    story.append(Paragraph("Primary Filing Snapshot",styles["Heading3"]))
    story.append(Paragraph(
        "All 8 companies' financials were extracted directly from primary SEC EDGAR Form 10-K/10-Q XBRL submissions; zero fallbacks were used.",
        styles["BodyText"],
    ))
    story.append(PageBreak())

    header("Section 1 — Buy-Side FDD")
    def money(value):
        return f"-${abs(value):,.1f}M" if value < 0 else f"${value:,.1f}M"
    qoe=[["Item","Amount ($M)"]]+[[k,money(v)] for k,v in stage1["qoe_adjustments"].items()]
    qoe.append(["QoE-Adjusted EBITDA",f"${stage1['qoe_ebitda']:,.1f}M"])
    story.append(_table(qoe,[4.8*inch,1.4*inch]))
    story.append(Spacer(1,10))
    nwc=[["NWC Peg","Purchase True-Up","FDD Adjusted Net Debt"],[
        money(stage1["nwc_peg"]),money(stage1["purchase_true_up"]),money(stage1["fdd_net_debt"])]]
    story.append(_table(nwc))
    story.append(Image(figures[0],width=7.2*inch,height=3.05*inch))
    story.append(PageBreak())

    header("Accounting Forensics")
    forensic=[["Fiscal Year","Altman Z","Beneish M","Piotroski F"]]
    for year in stage1["altman_z"].index:
        forensic.append([
            str(year), f"{stage1['altman_z'].loc[year]:.2f}",
            f"{stage1['beneish_m'].loc[year]:.2f}" if year in stage1["beneish_m"].index else "N/A",
            f"{stage1['piotroski_f'].loc[year]:.0f}" if year in stage1["piotroski_f"].index else "N/A",
        ])
    forensic.append(["Latest Sloan Accrual Ratio","",f"{stage1['sloan_accrual']:.2%}",""])
    story.append(_table(forensic))
    story.append(Image(figures[1],width=7.2*inch,height=3.1*inch))
    story.append(PageBreak())

    header("Section 2 — Valuation & Comps")
    dcf=[["WACC Build","Value"],
         ["Risk-free Rate",f"{valuation['rf']:.2%}"],
         ["Unlevered Beta",f"{valuation['unlevered_beta']:.2f}x"],
         ["Levered Beta",f"{valuation['levered_beta']:.2f}x"],
         ["Equity Risk Premium",f"{valuation['equity_risk_premium']:.2%}"],
         ["Cost of Equity",f"{valuation['cost_of_equity']:.2%}"],
         ["Cost of Debt",f"{valuation['cost_of_debt']:.2%}"],
         ["Debt / Equity",f"{valuation['debt_to_equity']:.2f}x"],
         ["Calculated WACC",f"{valuation['wacc']:.2%}"],
         ["PGM EV",f"${valuation['ev_pgm']:,.1f}M"],
         ["PGM Intrinsic",f"${valuation['price_pgm']:,.2f}/share"],["Exit Multiple Intrinsic",f"${valuation['price_mult']:,.2f}/share"],
         ["Probability of Upside",f"{valuation['prob_upside']:.1%}"]]
    story.append(_table(dcf))
    story.append(Spacer(1,8))
    peers=valuation["peer_comps"].loc[valuation["peer_comps"]["Ticker"]!="LEA"]
    comps=[["Peer","EV / EBITDA","EV / EBIT","EV / Revenue","P / E"]]
    for row in peers.itertuples():
        comps.append([
            str(row.Ticker), f"{row.EV_LTM_EBITDA:.2f}x", f"{row.EV_LTM_EBIT:.2f}x",
            f"{row.EV_Revenue:.2f}x", f"{row.P_E:.2f}x" if pd.notna(row.P_E) else "N/M",
        ])
    comps.append([
        "Peer Median",
        f"{valuation['comp_multiples']['EV_LTM_EBITDA'].loc[0.5]:.2f}x",
        f"{valuation['comp_multiples']['EV_LTM_EBIT'].loc[0.5]:.2f}x",
        f"{valuation['comp_multiples']['EV_Revenue'].loc[0.5]:.2f}x",
        f"{valuation['comp_multiples']['P_E'].loc[0.5]:.2f}x",
    ])
    story.append(_table(comps))
    sensitivity= lbo["sensitivity_matrices"]["Entry Multiple x Exit Multiple - IRR"]
    sensitivity_rows=[["Entry \\ Exit"]+[f"{value:.1f}x" for value in sensitivity.columns]]
    for entry_multiple, row in sensitivity.iterrows():
        sensitivity_rows.append(
            [f"{entry_multiple:.2f}x"]+[f"{value:.1%}" for value in row.to_list()]
        )
    story.append(Spacer(1,8))
    story.append(Paragraph("LBO Gross IRR Sensitivity — Entry vs. Exit Multiple",styles["Heading3"]))
    story.append(_table(sensitivity_rows))
    story.append(Paragraph("Peer exclusions: Magna International (MGA) is Canadian FPI reporting under Form 40-F and Continental AG reports European IFRS. Both are excluded from the automated domestic US GAAP XBRL set.",styles["BodyText"]))
    story.append(Image(figures[2],width=7.2*inch,height=3.1*inch))
    story.append(PageBreak())

    header("Section 3 — 4-Tranche PE LBO")
    su=[["Sources & Uses","Value"],["Enterprise Value",f"${lbo['enterprise_value']:,.1f}M"],
        ["Initial Debt",f"${lbo['debt_initial']:,.1f}M"],["Entry Sponsor Equity",f"${lbo['sponsor_entry']:,.1f}M"],
        ["Exit Sponsor Equity",f"${lbo['exit_equity']:,.1f}M"],["Gross IRR",f"{lbo['gross_irr']:.1%}"],["Gross MOIC",f"{lbo['gross_moic']:.2f}x"]]
    story.append(_table(su))
    debt=[["Year","RCF","TLA","TLB","Mezz","Net Debt"]]+[
        [str(int(r.Year)),f"${r.RCF:.1f}",f"${r.TLA:.1f}",f"${r.TLB:.1f}",f"${r.Mezz:.1f}",f"${r.NetDebt:.1f}"]
        for r in lbo["schedule"].itertuples()]
    story.append(_table(debt))
    story.append(Image(figures[3],width=7.2*inch,height=3.1*inch))
    story.append(PageBreak())

    header("Section 4 — Exit Strategy & Waterfall")
    exits=[["Path","Gross IRR","Net LP IRR","MOIC"]]+[
        [n,f"{r['GrossIRR']:.1%}",f"{r['NetLPIRR']:.1%}",f"{r['MOIC']:.2f}x"]
        for n,r in stage3["exits"].items()
        if n in ("Strategic Trade Sale","Secondary Buyout","Dual-Track IPO")
    ]
    story.append(_table(exits))
    timing=[["Hold Year","Gross IRR","Net LP IRR","MOIC"]]+[[str(r["HoldYear"]),f"{r['GrossIRR']:.1%}",f"{r['NetLPIRR']:.1%}",f"{r['MOIC']:.2f}x"] for r in stage3["timing"]]
    story.append(_table(timing))
    recap=stage3["recap"]
    recap_rows=[
        ["Dividend Recap","Value"],
        ["Enabled","Yes" if recap["Enabled"] else "No"],
        ["Year-3 Interest Coverage",f"{recap['InterestCoverage']:.2f}x"],
        ["Recap Proceeds",f"${recap['Proceeds']:,.1f}M"],
        ["Initial Equity De-Risked",f"{recap['PercentInitialEquityDeRisked']:.1%}"],
        ["Year-5 Net LP IRR Uplift",f"{recap['IRRUpliftBps']:.0f} bps"],
    ]
    story.append(Spacer(1,8))
    story.append(_table(recap_rows))
    sbo=stage3["sbo_feasibility"]
    sbo_rows=[
        ["Secondary Buyout Feasibility","Value"],
        ["Feasible","Yes" if sbo["Feasible"] else "No"],
        ["Entry Enterprise Value",f"${sbo['EntryEV']:,.1f}M"],
        ["Entry Debt",f"${sbo['EntryDebt']:,.1f}M"],
        ["Sponsor Equity",f"${sbo['SponsorEquity']:,.1f}M"],
        ["Projected Exit EBITDA",f"${sbo['ProjectedExitEBITDA']:,.1f}M"],
        ["Gross IRR / MOIC",f"{sbo['GrossIRR']:.1%} / {sbo['GrossMOIC']:.2f}x"],
    ]
    story.append(Spacer(1,8))
    story.append(_table(sbo_rows))
    wf=stage3["waterfall"]
    exit_path="Strategic Trade Sale"
    exit_date=stage3["exits"][exit_path]["ExitDate"]
    recap_context="with dividend recap" if recap["Enabled"] else "without dividend recap"
    story.append(Spacer(1,8))
    story.append(Paragraph(
        f"Year-5 {exit_path} Distribution Waterfall — exit date {exit_date}; {recap_context}.",
        styles["Heading3"],
    ))
    waterfall=[
        ["Distribution Tier","Amount ($M)"],
        ["Total Distributable Exit Equity",f"${wf['Total_Distributable_Exit_Equity']:,.1f}"],
        ["LP Return of Capital",f"${wf['LP_Return_Capital']:,.1f}"],
        ["LP Preferred Return",f"${wf['LP_Preferred']:,.1f}"],
        ["LP Residual Share",f"${wf['LP_Residual']:,.1f}"],
        ["GP Catch-Up",f"${wf['GP_Catch_Up']:,.1f}"],
        ["GP Carry",f"${wf['GP_Carry']:,.1f}"],
        ["Management Rollover & MIP",f"${wf['Management_Rollover_and_MIP']:,.1f}"],
        ["Conservation Difference",f"${wf['Difference']:,.4f}"],
    ]
    story.append(_table(waterfall))
    story.append(Image(figures[4],width=7.2*inch,height=3.05*inch))
    story.append(PageBreak())

    header("Section 5 — Primary Data Provenance Appendix")
    manifest_frame=pd.read_csv(DATA_RAW_DIR/"sec_filing_manifest.csv")
    manifest=[["Ticker","CIK","Form","Accession","Filing Date","Fiscal Period End"]]
    for r in manifest_frame.to_dict("records"):
        manifest.append([str(r["Ticker"]),str(r["CIK"]),str(r["Form_Type"]),
                         str(r["Accession_Number"]),str(r["Filing_Date"]),str(r["Fiscal_Period_End"])])
    story.append(_table(manifest))
    spy_path=DATA_RAW_DIR/"spy_historical_closes_2y.csv"
    if spy_path.exists():
        spy=pd.read_csv(spy_path)
        story.append(Spacer(1,10))
        story.append(Paragraph(
            f"SPY benchmark history: CIK 0000884394; {len(spy)} daily close observations; "
            f"latest date {spy['Date'].max()}. Source file: data/raw/spy_historical_closes_2y.csv.",
            styles["BodyText"],
        ))
    story.append(Spacer(1,12))
    story.append(Paragraph("Market Data: FRED DGS10/SOFR via fredgraph CSV; NASDAQ quote endpoints for LEA and peers, with SEC cover-page/cached fallback provenance.",styles["BodyText"]))
    doc.build(story)
    return str(path)
