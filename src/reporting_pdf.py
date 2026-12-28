"""8-10 page Investment Committee PDF memo."""
from __future__ import annotations

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image

from config import REPORTS_DIR, PALETTE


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
        ["Recommendation","QoE Adjusted EBITDA","DCF Intrinsic Range","Base LBO Gross IRR"],
        ["Proceed with conditions",f"${stage1['qoe_ebitda']:,.1f}M",
         f"${min(valuation['price_pgm'],valuation['price_mult']):,.2f}-${max(valuation['price_pgm'],valuation['price_mult']):,.2f}",
         f"{lbo['gross_irr']:.1%}"],
    ]
    story.append(_table(cover))
    story.append(Spacer(1,16))
    story.append(Paragraph("Primary Filing Snapshot",styles["Heading3"]))
    story.append(Paragraph("Lear Corporation CIK 0000842162; primary SEC EDGAR companyfacts and filing submissions are supplemented by transparent fallbacks if live endpoints throttle.",styles["BodyText"]))
    story.append(PageBreak())

    header("Section 1 — Buy-Side FDD")
    qoe=[["Item","Amount ($M)"]]+[[k,f"${v:,.1f}"] for k,v in stage1["qoe_adjustments"].items()]
    qoe.append(["QoE-Adjusted EBITDA",f"${stage1['qoe_ebitda']:,.1f}"])
    story.append(_table(qoe,[4.8*inch,1.4*inch]))
    story.append(Spacer(1,10))
    nwc=[["NWC Peg","Purchase True-Up","FDD Adjusted Net Debt"],[
        f"${stage1['nwc_peg']:,.1f}M",f"${stage1['purchase_true_up']:,.1f}M",f"${stage1['fdd_net_debt']:,.1f}M"]]
    story.append(_table(nwc))
    story.append(Image(figures[0],width=7.2*inch,height=3.05*inch))
    story.append(PageBreak())

    header("Accounting Forensics")
    forensic=[["Metric","Latest / Trend"],["Altman Z",f"{stage1['altman_z'].iloc[-1]:.2f}"],
              ["Beneish M",f"{stage1['beneish_m'].iloc[-1]:.2f}"],["Piotroski F",f"{stage1['piotroski_f'].iloc[-1]:.0f}"],
              ["Sloan Accrual Ratio",f"{stage1['sloan_accrual']:.2%}"]]
    story.append(_table(forensic))
    story.append(Image(figures[1],width=7.2*inch,height=3.1*inch))
    story.append(PageBreak())

    header("Section 2 — Valuation & Comps")
    dcf=[["Metric","Value"],["WACC",f"{valuation['wacc']:.1%}"],["PGM EV",f"${valuation['ev_pgm']:,.1f}M"],
         ["PGM Intrinsic",f"${valuation['price_pgm']:,.2f}/share"],["Exit Multiple Intrinsic",f"${valuation['price_mult']:,.2f}/share"],
         ["Probability of Upside",f"{valuation['prob_upside']:.1%}"]]
    story.append(_table(dcf))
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
    exits=[["Path","Gross IRR","MOIC"]]+[[n,f"{r['GrossIRR']:.1%}",f"{r['MOIC']:.2f}x"] for n,r in stage3["exits"].items()]
    story.append(_table(exits))
    timing=[["Hold Year","Gross IRR","Net LP IRR","MOIC"]]+[[str(r["HoldYear"]),f"{r['GrossIRR']:.1%}",f"{r['NetLPIRR']:.1%}",f"{r['MOIC']:.2f}x"] for r in stage3["timing"]]
    story.append(_table(timing))
    wf=stage3["waterfall"]
    waterfall=[["Distribution","Amount"],["LP Proceeds",f"${wf['LP']:,.1f}M"],["GP Carry",f"${wf['GP_Carry']:,.1f}M"],
               ["Management MIP",f"${wf['Management_MIP']:,.1f}M"],["Conservation Difference",f"${wf['Difference']:,.4f}M"]]
    story.append(_table(waterfall))
    story.append(Image(figures[4],width=7.2*inch,height=3.05*inch))
    story.append(PageBreak())

    header("Section 5 — Primary Data Provenance Appendix")
    manifest=[["Ticker","CIK","Form","Accession","Filing Date","Primary Tags"],
              ["LEA","0000842162","10-K","SEC submissions API","Latest available","Revenue / EBIT / D&A / debt / XBRL"],
              ["ADNT","0001725057","10-K","SEC submissions API","Latest available","US-GAAP peer set"],
              ["APTV","0001521332","10-K","SEC submissions API","Latest available","US-GAAP peer set"],
              ["ALV","0001034670","10-K","SEC submissions API","Latest available","US-GAAP peer set"],
              ["BWA","0000908255","10-K","SEC submissions API","Latest available","US-GAAP peer set"],
              ["DAN","0000026984","10-K","SEC submissions API","Latest available","US-GAAP peer set"],
              ["VC","0001111928","10-K","SEC submissions API","Latest available","US-GAAP peer set"],
              ["GNTX","0000579150","10-K","SEC submissions API","Latest available","US-GAAP peer set"]]
    story.append(_table(manifest))
    story.append(Spacer(1,12))
    story.append(Paragraph("Market Data: FRED DGS10/SOFR via fredgraph CSV; NASDAQ quote endpoints for LEA and peers, with SEC cover-page/cached fallback provenance.",styles["BodyText"]))
    doc.build(story)
    return str(path)
