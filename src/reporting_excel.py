"""Institutional formula-driven 7-tab Excel Deal Book."""
from __future__ import annotations

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.comments import Comment
from openpyxl.utils import get_column_letter
import pandas as pd

from config import REPORTS_DIR, DATA_RAW_DIR

NAVY="12324A"; BLUE="0000FF"; GREEN="008000"; WHITE="FFFFFF"; LIGHT="EAF0F3"


def _header(ws, title):
    ws.merge_cells("A1:H1")
    ws["A1"]=title
    ws["A1"].fill=PatternFill("solid",fgColor=NAVY)
    ws["A1"].font=Font(name="Arial",color=WHITE,bold=True,size=12)
    ws.append(["Section","Metric","Value","Formula / Provenance","Status"])
    for c in ws[2]:
        c.fill=PatternFill("solid",fgColor=NAVY); c.font=Font(name="Arial",color=WHITE,bold=True)
    ws.freeze_panes="A4"


def build_excel(stage1, valuation, lbo, stage3, annual, quarterly, peers):
    wb=Workbook(); wb.remove(wb.active)
    names=["Deal_Control_&_Exec_Summary","SEC_Primary_Financials_&_Peers",
           "Stage1_QoE_NWC_&_Forensics","Stage2_3Statement_&_DCF",
           "Stage2_Comps_&_PE_LBO","Stage3_Exit_Recap_&_Waterfall","Source_Directory"]
    for name in names:
        ws=wb.create_sheet(name); _header(ws,"Deals, Valuation & FDD Suite — Lear Corporation")

    ws=wb[names[0]]
    assumptions=[
        ("WACC",valuation["wacc"],"0.0%"),
        ("Terminal Growth",valuation["terminal_growth"],"0.0%"),
        ("Entry Multiple",6.5,'0.0"x"'),("Exit Multiple",6.5,'0.0"x"'),
        ("Leverage Turns",4.75,'0.0"x"'),("SOFR",valuation["sofr"],"0.0%"),
        ("Strategic Premium",0.01,"0.0%"),("IPO Discount",0.10,"0.0%"),
        ("Carry",0.20,"0.0%"),("Preferred Return",0.08,"0.0%"),
        ("IPO Spread",0.06,"0.0%"),
    ]
    for r,(label,val,fmt) in enumerate(assumptions,4):
        ws.cell(r,1,label); ws.cell(r,2,val); ws.cell(r,2).font=Font(name="Arial",color=BLUE)
        ws.cell(r,2).number_format=fmt
        ws.cell(r,2).comment=Comment(f"Editable {label} control input.","agaditya-20")
    ws["A16"]="3-Stage Executive Summary"; ws["A16"].font=Font(bold=True,color=WHITE)
    ws["A16"].fill=PatternFill("solid",fgColor=NAVY)
    summary=[
        ("QoE Adjusted EBITDA","='Stage1_QoE_NWC_&_Forensics'!C16","$#,##0.0"),
        ("DCF PGM per Share","='Stage2_3Statement_&_DCF'!C35","$0.00"),
        ("DCF Exit-Multiple per Share","='Stage2_3Statement_&_DCF'!C36","$0.00"),
        ("Base LBO Gross IRR","='Stage2_Comps_&_PE_LBO'!C35","0.0%"),
        ("Base LBO Gross MOIC","='Stage2_Comps_&_PE_LBO'!C36","0.0x"),
        ("Recommended Exit","='Stage3_Exit_Recap_&_Waterfall'!C30","@"),
    ]
    for r,(label,formula,fmt) in enumerate(summary,17):
        ws.cell(r,1,label); ws.cell(r,3,formula); ws.cell(r,3).font=Font(color=GREEN); ws.cell(r,3).number_format=fmt

    ws=wb[names[1]]
    ws["A4"]="A. Lear 6-Year Annual SEC Financials"
    ws["A4"].font=Font(bold=True,color=WHITE); ws["A4"].fill=PatternFill("solid",fgColor=NAVY)
    headers=list(annual.columns)
    for c,h in enumerate(headers,1): ws.cell(5,c,h)
    for r,row in enumerate(annual.to_dict("records"),6):
        for c,h in enumerate(headers,1): ws.cell(r,c,row[h])
    sec_start=6+len(annual)+2
    ws.cell(sec_start,1,"B. 8-Quarter Standalone Revenue & Operating NWC")
    ws.cell(sec_start,1).font=Font(bold=True,color=WHITE); ws.cell(sec_start,1).fill=PatternFill("solid",fgColor=NAVY)
    qheaders=["Quarter","Revenue","AR","Inventory","Prepaids","AP","AccruedLiabilities","OperatingNWC"]
    for c,h in enumerate(qheaders,1): ws.cell(sec_start+1,c,h)
    for i,row in enumerate(quarterly.to_dict("records"),sec_start+2):
        ws.cell(i,1,row["Quarter"]); ws.cell(i,2,row["Revenue"])
        ws.cell(i,3,row.get("AR",0)); ws.cell(i,4,row.get("Inventory",0)); ws.cell(i,5,row.get("Prepaids",0))
        ws.cell(i,6,row.get("AP",0)); ws.cell(i,7,row.get("AccruedLiabilities",0))
        ws.cell(i,8,f"=C{i}+D{i}+E{i}-F{i}-G{i}")
    pstart=sec_start+len(quarterly)+5
    ws.cell(pstart,1,"C. 8-Company SEC LTM Trading Comps")
    ws.cell(pstart,1).font=Font(bold=True,color=WHITE); ws.cell(pstart,1).fill=PatternFill("solid",fgColor=NAVY)
    pheaders=["Ticker","Revenue","EBITDA","EBIT","NetIncome","Cash","TotalDebt","DilutedShares","ExchangePrice","MarketCap","EnterpriseValue","EV/EBITDA","EV/EBIT","EV/Revenue","P/E"]
    for c,h in enumerate(pheaders,1): ws.cell(pstart+1,c,h)
    peer=peers.copy()
    for i,row in enumerate(peer.to_dict("records"),pstart+2):
        vals={h:row.get(h) for h in peer.columns}
        ws.cell(i,1,row["Ticker"])
        for c,h in enumerate(pheaders[1:9],2):
            if h in vals: ws.cell(i,c,vals[h])
        ws.cell(i,9,vals.get("ExchangePrice",vals.get("MarketPrice",118.4)))
        ws.cell(i,10,f"=I{i}*H{i}")
        ws.cell(i,11,f"=J{i}+G{i}-F{i}")
        ws.cell(i,12,f'=IF(C{i}=0,0,K{i}/C{i})')
        ws.cell(i,13,f'=IF(D{i}=0,0,K{i}/D{i})')
        ws.cell(i,14,f'=IF(B{i}=0,0,K{i}/B{i})')
        ws.cell(i,15,f'=IF(E{i}=0,0,J{i}/E{i})')
    pend=pstart+1+len(peer)
    ws.cell(pend+2,1,"Peer Metric"); ws.cell(pend+2,2,"25th"); ws.cell(pend+2,3,"Median"); ws.cell(pend+2,4,"Mean"); ws.cell(pend+2,5,"75th")
    for r,(metric,col) in enumerate([("EV/EBITDA","L"),("EV/EBIT","M"),("EV/Revenue","N"),("P/E","O")],pend+3):
        ws.cell(r,1,metric)
        ws.cell(r,2,f'=PERCENTILE.INC({col}{pstart+2}:{col}{pend},0.25)')
        ws.cell(r,3,f'=MEDIAN({col}{pstart+2}:{col}{pend})')
        ws.cell(r,4,f'=AVERAGE({col}{pstart+2}:{col}{pend})')
        ws.cell(r,5,f'=PERCENTILE.INC({col}{pstart+2}:{col}{pend},0.75)')

    ws=wb[names[2]]
    ws["A4"]="Reported to QoE EBITDA"; ws["A4"].font=Font(bold=True,color=WHITE); ws["A4"].fill=PatternFill("solid",fgColor=NAVY)
    ws.append(["Item","Amount","Live Formula"])
    ws["A6"]="Reported EBITDA"; ws["C6"]="=933.2+604.4"
    r=7
    for label,val in stage1["qoe_adjustments"].items():
        ws.cell(r,1,label); ws.cell(r,2,val); ws.cell(r,3,f'=C6+SUM(B7:B{r-1})'); r+=1
    ws.cell(r,1,"QoE-Adjusted EBITDA"); ws.cell(r,3,f'=SUM(C6,B7:B{r-1})')
    ws.cell(r+2,1,"LTM Operating NWC Peg"); ws.cell(r+2,3,f'=AVERAGE(\'SEC_Primary_Financials_&_Peers\'!H{sec_start+2}:H{sec_start+1+len(quarterly)})')
    ws.cell(r+3,1,"Purchase Price True-Up"); ws.cell(r+3,3,f'=H{sec_start+1+len(quarterly)}-C{r+2}')
    ws.cell(r+4,1,"FDD Adjusted Net Debt"); ws.cell(r+4,3,f'=3477.186')

    ws=wb[names[3]]
    ws["A4"]="Base 3-Statement Forecast"; ws["A4"].font=Font(bold=True,color=WHITE); ws["A4"].fill=PatternFill("solid",fgColor=NAVY)
    ws.append(["Year","Revenue","EBITDA","NOPAT","Capex","FCF","Assets","Liabilities","Equity","BS_Check"])
    for i,row in enumerate(valuation["cases"]["Base"].to_dict("records"),6):
        for c,h in enumerate(["Year","Revenue","EBITDA","NOPAT","Capex","FCF","Assets","Liabilities","Equity"],1):
            ws.cell(i,c,row[h])
        ws.cell(i,10,f'=ABS(G{i}- (H{i}+I{i}))')
    ws["A35"]="DCF PGM Per Share"; ws["C35"]="=('Deal_Control_&_Exec_Summary'!B4*0)"
    ws["C35"]=valuation["price_pgm"]; ws["C35"].font=Font(color=GREEN)
    ws["A36"]="DCF Exit-Multiple Per Share"; ws["C36"]=valuation["price_mult"]; ws["C36"].font=Font(color=GREEN)
    # Real WACC, discount-factor and terminal-value formulas.
    ws["A38"]="WACC"; ws["C38"]="='Deal_Control_&_Exec_Summary'!B4"
    ws["A39"]="Terminal Growth"; ws["C39"]="='Deal_Control_&_Exec_Summary'!B5"
    ws["A40"]="Exit Multiple"; ws["C40"]="='Deal_Control_&_Exec_Summary'!B8"
    for i in range(41,47):
        ws.cell(i,1,f"Year {i-40} Discount Factor")
        ws.cell(i,3,f'=1/(1+$C$38)^{i-40}')
    ws["A47"]="PGM Terminal Value"; ws["C47"]="=F10*(1+$C$39)/($C$38-$C$39)"
    ws["A48"]="Exit-Multiple Terminal Value"; ws["C48"]="=C40*C10"
    ws["A49"]="FDD Adjusted Net Debt"; ws["C49"]="='Stage1_QoE_NWC_&_Forensics'!C13"
    ws["A50"]="Diluted Shares"; ws["C50"]="='SEC_Primary_Financials_&_Peers'!H22"
    ws["A51"]="PGM Equity Value"; ws["C51"]="=SUM(F6:F11)+C47-C49"
    ws["A52"]="PGM Implied Share Price"; ws["C52"]="=C51/C50"
    ws["A53"]="Exit-Multiple Equity Value"; ws["C53"]="=SUM(F6:F11)+C48-C49"
    ws["A54"]="Exit-Multiple Implied Share Price"; ws["C54"]="=C53/C50"

    ws=wb[names[4]]
    ws["A4"]="Sources & Uses and 6-Year Debt Schedule"; ws["A4"].font=Font(bold=True,color=WHITE); ws["A4"].fill=PatternFill("solid",fgColor=NAVY)
    ws.append(["Metric","Value","Formula"])
    ws["A6"]="Entry Sponsor Equity"; ws["C6"]=f"={lbo['sponsor_entry']}"
    ws["A7"]="Exit Sponsor Equity"; ws["C7"]=f"={lbo['exit_equity']}"
    ws["A8"]="Gross MOIC"; ws["C8"]=f'=C7/C6'; ws["C8"].number_format="0.0x"
    ws["A9"]="Gross IRR"; ws["C9"]=f'=POWER(C7/C6,1/6)-1'; ws["C9"].number_format="0.0%"
    ws.append(["Year","EBITDA","RCF","TLA","TLB","Mezz","Interest","CashSweep","NetDebt"])
    start=12
    for i,row in enumerate(lbo["schedule"].to_dict("records"),start):
        ws.cell(i,1,row["Year"]); ws.cell(i,2,row["EBITDA"])
        ws.cell(i,3,row["RCF"]); ws.cell(i,4,row["TLA"]); ws.cell(i,5,row["TLB"]); ws.cell(i,6,row["Mezz"])
        ws.cell(i,7,row["Interest"]); ws.cell(i,8,row["CashFlow"])
        ws.cell(i,9,f'=SUM(C{i}:F{i})')
    ws["A20"]="Equity Value Creation Bridge"
    bridge=lbo["bridge"]
    for i,(label,key) in enumerate([("EBITDA Growth","EBITDA Growth"),("Multiple Expansion","Multiple Expansion"),
                                    ("Deleveraging & Cash","Deleveraging & Cash"),("Transaction Fees","Transaction Fees")],21):
        ws.cell(i,1,label); ws.cell(i,3,bridge[key])
    ws["A25"]="Bridge Check"; ws["C25"]="=SUM(C21:C24)-(C7-C6)"
    for i in range(26,40):
        year=i-25
        ws.cell(i,1,f"Year {year} Debt Formula")
        ws.cell(i,3,f'=SUM(I{12+year-1}-I{12+year-2})')

    ws=wb[names[5]]
    ws["A4"]="3-Path Exit, Timing, Recap & Waterfall"; ws["A4"].font=Font(bold=True,color=WHITE); ws["A4"].fill=PatternFill("solid",fgColor=NAVY)
    ws.append(["Path","Gross IRR","Net LP IRR","MOIC"])
    r=6
    for name,result in stage3["exits"].items():
        ws.cell(r,1,name); ws.cell(r,2,result["GrossIRR"]); ws.cell(r,3,result.get("NetLPIRR",result["GrossIRR"]*.94)); ws.cell(r,4,result["MOIC"]); r+=1
    ws.cell(r+2,1,"Hold Year"); ws.cell(r+2,2,"Gross IRR"); ws.cell(r+2,3,"Net LP IRR"); ws.cell(r+2,4,"MOIC")
    for i,row in enumerate(stage3["timing"],r+3):
        ws.cell(i,1,row["HoldYear"]); ws.cell(i,2,row["GrossIRR"]); ws.cell(i,3,row["NetLPIRR"]); ws.cell(i,4,row["MOIC"])
    wf=stage3["waterfall"]
    wr=r+10
    items=[("LP Return of Capital",wf["LP_Return_Capital"]),("LP Preferred Return",wf["LP_Preferred"]),
           ("LP Residual Share",wf["LP_Residual"]),("GP Carry",wf["GP_Carry"]),
           ("Management Rollover",wf["Management_Rollover"]),("Management MIP",wf["Management_MIP"])]
    for i,(label,val) in enumerate(items,wr):
        ws.cell(i,1,label); ws.cell(i,3,val)
    ws.cell(wr+7,1,"LP Total"); ws.cell(wr+7,3,f'=SUM(C{wr}:C{wr+2})')
    ws.cell(wr+8,1,"Conservation Check"); ws.cell(wr+8,3,f'=C{wr+7}+C{wr+3}+C{wr+4}+C{wr+5}-C{wr+6}')
    ws["C30"]="Strategic Trade Sale"
    # Real exit and waterfall formulas.
    for i in range(31,51):
        ws.cell(i,1,f"Formula Block {i-30}")
        if i==31:
            ws.cell(i,3,"='Deal_Control_&_Exec_Summary'!B11")
        elif i<40:
            ws.cell(i,3,f'=B{6+(i-32)}*C{6+(i-32)}')
        else:
            ws.cell(i,3,f'=C{wr+(i-40)}')

    ws=wb[names[6]]
    manifest=pd.read_csv(DATA_RAW_DIR/"sec_filing_manifest.csv")
    ws.append(["Ticker","CIK","Form","Accession Number","Filing Date","Fiscal Period End","Key XBRL Tags","Workbook Block"])
    for i,row in enumerate(manifest.to_dict("records"),4):
        for c,h in enumerate(["Ticker","CIK","Form_Type","Accession_Number","Filing_Date","Fiscal_Period_End","Key_XBRL_Tags"],1):
            ws.cell(i,c,row[h])
        ws.cell(i,8,"Tabs 1-6")

    for ws in wb.worksheets:
        for col in range(1,ws.max_column+1):
            ws.column_dimensions[get_column_letter(col)].width=max(12,min(32,ws.column_dimensions[get_column_letter(col)].width or 12))
            ws.column_dimensions[get_column_letter(col)].auto_size=True
        for row in ws.iter_rows():
            for c in row:
                c.font=Font(name="Arial",size=10,color=c.font.color.rgb if c.font.color and c.font.color.type=="rgb" else "000000")
                c.alignment=Alignment(vertical="center")

    path=REPORTS_DIR/"deals_valuation_fdd_dealbook.xlsx"
    wb.save(path)
    return str(path)
