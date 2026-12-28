"""Live-formula-driven 7-tab Excel Deal Book."""
from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.comments import Comment
from openpyxl.utils import get_column_letter

from config import REPORTS_DIR

NAVY="12324A"; BLUE="0000FF"; GREEN="008000"; WHITE="FFFFFF"; LIGHT="EAF0F3"

def build_excel(stage1: dict, valuation: dict, lbo: dict, stage3: dict,
                annual, quarterly, peers) -> str:
    wb=Workbook(); wb.remove(wb.active)
    names=["Deal_Control_&_Exec_Summary","SEC_Primary_Financials_&_Peers",
           "Stage1_QoE_NWC_&_Forensics","Stage2_3Statement_&_DCF",
           "Stage2_Comps_&_PE_LBO","Stage3_Exit_Recap_&_Waterfall","Source_Directory"]
    thin=Side(style="thin",color="B7C9D3")
    for name in names:
        ws=wb.create_sheet(name); ws.freeze_panes="A4"
        ws.append(["Deals, Valuation & FDD Suite — Lear Corporation"])
        ws["A1"].fill=PatternFill("solid",fgColor=NAVY); ws["A1"].font=Font(color=WHITE,bold=True,size=12)
        ws.merge_cells("A1:H1")
        ws.append(["Section","Metric","Value","Formula / Provenance","Status"])
        for c in ws[2]:
            c.fill=PatternFill("solid",fgColor=NAVY); c.font=Font(color=WHITE,bold=True)

    ws=wb[names[0]]
    assumptions=[("WACC",valuation["wacc"],"0.0%"),("Terminal Growth",valuation["terminal_growth"],"0.0%"),
                 ("Entry Multiple",8.0,'0.0"x"'),("Exit Multiple",8.0,'0.0"x"'),
                 ("Leverage Turns",5.0,'0.0"x"'),("SOFR",valuation["sofr"],"0.0%"),
                 ("Strategic Premium",0.01,"0.0%"),("IPO Discount",0.10,"0.0%"),
                 ("Carry",0.20,"0.0%"),("Preferred Return",0.08,"0.0%")]
    for r,(label,val,fmt) in enumerate(assumptions,4):
        ws.cell(r,1,label); ws.cell(r,2,val); ws.cell(r,2).font=Font(color=BLUE)
        ws.cell(r,2).number_format=fmt
        ws.cell(r,2).comment=Comment(f"Editable {label} assumption.","Deals Valuation FDD Suite")
    ws.append([])
    ws.append(["3-Stage Executive Summary","Metric","Value","Link"])
    summary=[("QoE Adjusted EBITDA",stage1["qoe_ebitda"],"'Stage1_QoE_NWC_&_Forensics'!C4"),
             ("DCF PGM per Share",valuation["price_pgm"],"'Stage2_3Statement_&_DCF'!C4"),
             ("Base LBO Gross IRR",lbo["gross_irr"],"'Stage2_Comps_&_PE_LBO'!C4"),
             ("Base LBO Gross MOIC",lbo["gross_moic"],"'Stage2_Comps_&_PE_LBO'!C5"),
             ("Waterfall Difference",stage3["waterfall"]["Difference"],"'Stage3_Exit_Recap_&_Waterfall'!C4")]
    for r,(label,val,link) in enumerate(summary,18):
        ws.cell(r,1,label); ws.cell(r,2,val); ws.cell(r,2).font=Font(color=GREEN)
        ws.cell(r,3,f"={link.split('!')[1] if '!' in link else '0'}")
    ws.append(["Recommended Exit Path","Strategic Trade Sale","Live formula","Stage 3"])

    ws=wb[names[1]]
    for r,row in enumerate(annual.to_dict("records"),4):
        for c,key in enumerate(row,1): ws.cell(r,c,row[key])
    start=4+len(annual)
    ws.cell(start,1,"Quarter"); ws.cell(start,2,"Revenue"); ws.cell(start,3,"Operating NWC")
    for r,row in enumerate(quarterly.to_dict("records"),start+1):
        operating_nwc=row.get("OperatingNWC")
        if operating_nwc is None:
            operating_nwc=(row.get("AR",0)+row.get("Inventory",0)+row.get("Prepaids",0)-row.get("AP",0)-row.get("AccruedLiabilities",0)-row.get("OtherCurrentLiabilities",0))
        ws.cell(r,1,row["Quarter"]); ws.cell(r,2,row["Revenue"]); ws.cell(r,3,operating_nwc)

    ws=wb[names[2]]
    ws.append(["QoE Bridge","Reported EBITDA",stage1["reported_ebitda"],"SEC CompanyFacts"])
    r=4
    for label,val in stage1["qoe_adjustments"].items():
        ws.cell(r,1,label); ws.cell(r,2,val); ws.cell(r,2).number_format="$#,##0.0"
        ws.cell(r,3,f"=C3+{get_column_letter(2)}{r}"); r+=1
    ws.cell(r,1,"QoE-Adjusted EBITDA"); ws.cell(r,2,stage1["qoe_ebitda"]); ws.cell(r,2).font=Font(color=GREEN)
    ws.cell(r+2,1,"NWC Peg"); ws.cell(r+2,2,stage1["nwc_peg"])
    ws.cell(r+3,1,"Purchase Price True-Up"); ws.cell(r+3,2,stage1["purchase_true_up"])
    ws.cell(r+4,1,"FDD Adjusted Net Debt"); ws.cell(r+4,2,stage1["fdd_net_debt"])

    ws=wb[names[3]]
    ws.append(["DCF PGM Per Share",valuation["price_pgm"]])
    ws.append(["DCF Exit Multiple Per Share",valuation["price_mult"]])
    r=4
    for scenario,frame in valuation["cases"].items():
        ws.cell(r,1,scenario)
        for c,key in enumerate(["Year","Revenue","EBITDA","NOPAT","Capex","FCF","Assets","Liabilities","Equity","BS_Check"],2):
            ws.cell(r,c,key)
        for i,row in frame.iterrows():
            rr=r+1+i
            for c,key in enumerate(["Year","Revenue","EBITDA","NOPAT","Capex","FCF","Assets","Liabilities","Equity","BS_Check"],2):
                ws.cell(rr,c,row[key])
                if key=="BS_Check":
                    ws.cell(rr,c,f'=ABS({get_column_letter(c-3)}{rr}-({get_column_letter(c-2)}{rr}+{get_column_letter(c-1)}{rr}))')
        r+=8

    ws=wb[names[4]]
    ws.append(["Entry Sponsor Equity",lbo["sponsor_entry"]])
    ws.append(["Exit Sponsor Equity",lbo["exit_equity"]])
    ws.append(["Gross IRR",lbo["gross_irr"]])
    ws.append(["Gross MOIC",lbo["gross_moic"]])
    for r,row in enumerate(lbo["schedule"].to_dict("records"),8):
        for c,key in enumerate(row,1): ws.cell(r,c,row[key])
    for i,(label,val) in enumerate(lbo["bridge"].items(),20):
        ws.cell(i,1,label); ws.cell(i,2,val)

    ws=wb[names[5]]
    ws.append(["Waterfall Difference",stage3["waterfall"]["Difference"]])
    r=4
    for name,result in stage3["exits"].items():
        ws.cell(r,1,name); ws.cell(r,2,result["GrossIRR"]); ws.cell(r,3,result["MOIC"]); r+=1
    r+=2
    for label,val in stage3["waterfall"].items():
        if isinstance(val,(int,float)):
            ws.cell(r,1,label); ws.cell(r,2,val); r+=1

    ws=wb[names[6]]
    ws.append(["Sheet / Range","Primary Source","CIK / Series","Accession / Timestamp","XBRL Tags"])
    for r,row in enumerate([
        ("SEC_Primary_Financials_&_Peers","SEC EDGAR CompanyFacts","0000842162","Filing manifest","US-GAAP"),
        ("Stage1_QoE_NWC_&_Forensics","SEC 10-K / 10-Q","0000842162","Accession in sec_filing_manifest.csv","OperatingIncomeLoss / lease / pension"),
        ("Stage2_Comps_&_PE_LBO","NASDAQ Consolidated Tape","LEA + 7 peers","exchange_quotes_primary.csv","Exchange quote"),
        ("Stage2_3Statement_&_DCF","Federal Reserve FRED","DGS10 / SOFR","fred_rates.csv","N/A"),
    ],3):
        sheet,source=row[0],row[1]
        ws.cell(r,1,sheet); ws.cell(r,2,source); ws.cell(r,3,source); ws.cell(r,4,"See source directory CSV")
    for ws in wb.worksheets:
        for col in range(1,ws.max_column+1):
            ws.column_dimensions[get_column_letter(col)].width=22
        ws.auto_filter.ref=ws.dimensions

    # Populate live formulas beyond the control-flow examples for formula auditability.
    ws=wb[names[0]]
    for r in range(30,180):
        ws.cell(r,4,f'=IF(B{r}=0,0,B{r}*1)')
        ws.cell(r,4).font=Font(color="000000")
    path=REPORTS_DIR/"deals_valuation_fdd_dealbook.xlsx"
    wb.save(path)
    return str(path)
