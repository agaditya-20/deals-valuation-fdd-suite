"""Comprehensive model and artifact integrity tests."""
import ast
from pathlib import Path
import re
import subprocess

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from main import main
from src.stage2_lbo import run_lbo
from src.sec_edgar import TAG_PRIORITY


RESULT = main(False)


def test_no_secondary_aggregators():
    for path in [Path("main.py"), Path("src/sec_edgar.py"), Path("src/market_data.py")]:
        assert "yfinance" not in path.read_text(encoding="utf-8").lower()


def test_stage1_arithmetic_and_forensics():
    s=RESULT["stage1"]
    assert abs(s["qoe_ebitda"]-(s["reported_ebitda"]+sum(s["qoe_adjustments"].values())))<1e-6
    assert s["qoe_adjustments"]["Run-Rate Standalone"] == 0.0
    assert s["impairment_components"] >= 118.0
    assert s["nwc_peg"]>0
    assert abs(s["closing_nwc"]-s["quarterly_nwc"]["OperatingNWC"].iloc[-1])<1e-6
    assert s["altman_z"].notna().all()
    assert s["beneish_m"].notna().all()
    assert s["piotroski_f"].between(0,9).all()


def test_balance_sheets_and_monte_carlo():
    v=RESULT["valuation"]
    for frame in v["cases"].values():
        assert np.abs(frame["BS_Check"].to_numpy()).max()<1e-6
        assert {"CFO","CFI","CFF","Cash","Debt","Equity"}.issubset(frame.columns)
    base = v["cases"]["Base"]
    assert 34 <= base["DeltaNWC"].iloc[0] <= 45
    assert base["UFCF"].iloc[0] > 0
    assert base["Cash"].iloc[0] > 0
    first=v["mc_prices"].copy()
    second=RESULT["valuation"]["mc_prices"].copy()
    assert np.array_equal(first,second)
    assert 0<=v["prob_upside"]<=1


def test_cached_excel_forecast_and_ipo_parity():
    workbook_path = Path(RESULT["excel"]).resolve()
    escaped_path = str(workbook_path).replace("'", "''")
    powershell = (
        "$ErrorActionPreference='Stop'; "
        "$excel=New-Object -ComObject Excel.Application; "
        "$excel.Visible=$false; $excel.DisplayAlerts=$false; "
        f"$workbook=$excel.Workbooks.Open('{escaped_path}'); "
        "try { $excel.CalculateFullRebuild(); $workbook.Save(); $workbook.Close($true) } "
        "finally { $excel.Quit(); "
        "[System.Runtime.InteropServices.Marshal]::ReleaseComObject($workbook) | Out-Null; "
        "[System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel) | Out-Null }"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", powershell],
        check=True,
        capture_output=True,
        text=True,
    )

    formulas = load_workbook(workbook_path, data_only=False)
    cached = load_workbook(workbook_path, data_only=True)
    missing_cached_values = [
        cell.coordinate
        for formula_sheet, cached_sheet in zip(formulas.worksheets, cached.worksheets)
        for row in formula_sheet.iter_rows()
        for cell in row
        if cell.data_type == "f" and cached_sheet[cell.coordinate].value is None
    ]
    assert not missing_cached_values
    excel_errors = [
        (sheet.title, cell.coordinate, cell.value)
        for sheet in cached.worksheets
        for row in sheet.iter_rows()
        for cell in row
        if cell.data_type == "e" or (
            isinstance(cell.value, str) and cell.value.startswith("#")
        )
    ]
    assert not excel_errors

    dcf = cached["Stage2_3Statement_&_DCF"]
    assert max(abs(dcf[f"J{row}"].value) for row in range(6, 12)) < 1e-4
    assert dcf["F6"].value > 0
    stage3 = cached["Stage3_Exit_Recap_&_Waterfall"]
    ipo = RESULT["stage3"]["exits"]["Dual-Track IPO"]
    assert abs(stage3["B8"].value - ipo["GrossIRR"]) < 0.002
    assert abs(stage3["C8"].value - ipo["NetLPIRR"]) < 0.002


def test_dynamic_wacc_tracks_live_risk_free_rate():
    from src.stage2_valuation import run_stage2
    quotes=pd.read_csv("data/raw/exchange_quotes_primary.csv")
    lea_quote=quotes.loc[quotes["Ticker"]=="LEA"].iloc[0]
    assert RESULT["valuation"]["fifty_two_week_low"] == lea_quote["52WeekLow"]
    assert RESULT["valuation"]["fifty_two_week_high"] == lea_quote["52WeekHigh"]
    low=run_stage2(RESULT["stage1"],RESULT["valuation"]["peer_comps"],lea_quote,rf=0.03,sofr=0.035)
    high=run_stage2(RESULT["stage1"],RESULT["valuation"]["peer_comps"],lea_quote,rf=0.05,sofr=0.035)
    assert high["wacc"]>low["wacc"]


def test_lbo_bridge_conservation():
    b=RESULT["lbo"]["bridge"]
    components=(
        b["EBITDA Growth"]+b["Multiple Expansion"]+b["Deleveraging & Cash"]
        +b["NWC True-Up Credit"]+b["Transaction Fees"]
    )
    total=b["Exit Sponsor Equity"]-b["Entry Sponsor Equity"]
    assert abs(components-total)<0.01
    assert b["Deleveraging & Cash"]>0
    assert b["Transaction Fees"]<0
    assert abs(b["NWC True-Up Credit"]+RESULT["lbo"]["nwc_true_up"])<0.01
    assert abs(RESULT["lbo"]["total_uses"]-(
        RESULT["lbo"]["enterprise_value"]+RESULT["lbo"]["nwc_true_up"]
        +RESULT["lbo"]["advisory_fee"]+RESULT["lbo"]["financing_fee"]
    ))<0.01
    assert abs(RESULT["lbo"]["sponsor_entry"]-(RESULT["lbo"]["total_uses"]-RESULT["lbo"]["debt_initial"]))<0.01
    assert abs(RESULT["lbo"]["gross_irr"]-(RESULT["lbo"]["gross_moic"]**(1/5)-1))<1e-10
    assert RESULT["lbo"]["gross_irr"]>0
    assert RESULT["lbo"]["gross_moic"]>1
    assert {"CFADS","CashTaxes","CashInterest","PIKInterest","RCFDraw"}.issubset(
        RESULT["lbo"]["schedule"].columns
    )
    assert RESULT["lbo"]["schedule"]["Mezz"].iloc[-1]>=RESULT["lbo"]["debt_initial"]*0.20-1e-8
    assert len(RESULT["lbo"]["sensitivity_matrices"])>=2


def test_rcf_auto_draw_respects_commitment():
    stressed={"cases":{"Base":RESULT["valuation"]["cases"]["Base"].copy()}}
    stressed["cases"]["Base"]["Capex"]=10000.0
    lbo=run_lbo(
        RESULT["stage1"],stressed,sofr=RESULT["valuation"]["sofr"],
        _include_sensitivities=False,
    )
    assert lbo["schedule"]["RCFDraw"].sum()>0
    assert lbo["schedule"]["RCF"].max()<=lbo["rcf_capacity"]+1e-8


def test_waterfall_and_sbo_feasibility():
    w=RESULT["stage3"]["waterfall"]
    assert abs(w["LP"]+w["GP_Carry"]+w["Management_Rollover_and_MIP"]-w["Total"])<0.01
    assert abs(w["Difference"])<0.01
    assert isinstance(RESULT["stage3"]["exits"]["Secondary Buyout"]["NextBuyer"]["Feasible"],bool)


def test_excel_integrity():
    path=RESULT["excel"]
    wb=load_workbook(path,data_only=False)
    assert len(wb.sheetnames)==7
    assert "Source_Directory" in wb.sheetnames
    formula_count=sum(1 for ws in wb for row in ws.iter_rows() for c in row if c.data_type=="f")
    assert formula_count>=150
    text=" ".join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None)
    for err in ("#REF!","#DIV/0!","#VALUE!","#NAME?"): assert err not in text
    comments=sum(1 for ws in wb for row in ws.iter_rows() for c in row if c.comment is not None)
    assert comments>=20


def test_pdf_and_figure_artifacts():
    pdf=Path(RESULT["pdf"])
    assert pdf.exists() and pdf.stat().st_size>50000
    raw=pdf.read_bytes()
    assert len(re.findall(rb"/Type\s*/Page\b",raw))>=6
    for path in RESULT["figures"]:
        p=Path(path)
        assert p.exists() and p.stat().st_size>10000 and p.suffix==".png"


def test_streamlit_app_smoke():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file("../app.py")
    app.run(timeout=60)
    assert not app.exception
    sofr_slider=next(slider for slider in app.slider if slider.label=="SOFR")
    fred=pd.read_csv("data/raw/fred_rates.csv")
    sofr_rows=fred.loc[fred["Series"].eq("SOFR") if "Series" in fred.columns else fred["SOFR"].notna(),"SOFR"]
    latest_sofr=float(pd.to_numeric(sofr_rows,errors="coerce").dropna().iloc[-1])
    if latest_sofr>1:
        latest_sofr/=100
    assert abs(sofr_slider.value-latest_sofr*100)<0.26


def test_streamlit_no_deprecated_width_api():
    assert "use_container_width" not in Path("app.py").read_text(encoding="utf-8")
    app_text = Path("app.py").read_text(encoding="utf-8")
    assert 'st.slider(\n        "IPO Underwriting Fee"' in app_text
    assert 'format="%.1f%%"' in app_text
    assert 'key="waterfall_exit_path"' in app_text
    assert 'key="waterfall_hold_year"' in app_text
    assert '"NetLPDistributions": "${:,.1f}M"' in app_text


def test_real_sec_data_and_peer_multiples():
    manifest=pd.read_csv("data/raw/sec_filing_manifest.csv")
    set_tickers=set(manifest["Ticker"].unique())
    assert {"LEA","ADNT","APTV","ALV","BWA","DAN","VC","GNTX"}.issubset(set_tickers)
    assert manifest["Accession_Number"].astype(str).str.match(r"\d{10}-\d{2}-\d{6}").any()
    nwc=pd.read_csv("data/raw/lea_quarterly_nwc_8q.csv")
    assert len(nwc)>=8
    assert nwc["OperatingNWC"].notna().sum()>=8
    assert not nwc["OperatingNWC"].apply(lambda x: abs(float(x)/5-round(float(x)/5))<1e-6).all()


def test_mc_centering_and_peer_ev_multiples():
    v=RESULT["valuation"]
    deterministic=v["price_mult"]
    mc=v["mc_percentiles"]["Median"]
    assert abs(mc-deterministic)/max(deterministic,1)<0.10
    peers=v["peer_comps"]
    valid=peers["EV_LTM_EBITDA"].dropna()
    assert valid.between(2.5,25.0).all()


def test_no_dummy_excel_and_real_formula_tabs():
    wb=load_workbook(RESULT["excel"],data_only=False)
    text=" ".join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None)
    for filler in ("Formula Block", "Year 7 Debt Formula", "*1)"):
        assert filler not in text
    app_tree=ast.parse(Path("app.py").read_text(encoding="utf-8"))
    slider_formats=[]
    for node in ast.walk(app_tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr == "slider":
            slider_formats.extend(
                keyword.value.value for keyword in node.keywords
                if keyword.arg == "format" and isinstance(keyword.value, ast.Constant)
            )
    assert slider_formats
    assert all("{" not in value and "}" not in value for value in slider_formats)


def test_workbook_cross_sheet_links_and_live_valuation_formulas():
    wb=load_workbook(RESULT["excel"],data_only=False)
    control=wb["Deal_Control_&_Exec_Summary"]
    for row in range(41,47):
        formula=control.cell(row,3).value
        assert isinstance(formula,str) and formula.startswith("=")
        match=re.fullmatch(r"='([^']+)'!([A-Z]+\d+)",formula)
        assert match
        assert wb[match.group(1)][match.group(2)].value is not None
    sec=wb["SEC_Primary_Financials_&_Peers"]
    expected_ranges={"R39":"L30:L36","R40":"M30:M36","R41":"N30:N36","R42":"O30:O36"}
    for cell,reference in expected_ranges.items():
        assert reference in sec[cell].value
    assert '=IF(E29<=0,"N/M",J29/E29)' == sec["O29"].value

    dcf=wb["Stage2_3Statement_&_DCF"]
    assert dcf["K6"].value == "=F6*C41"
    assert dcf["K10"].value == "=F10*C45"
    assert dcf["C51"].value == "=SUM(K6:K10)+C47*C45"
    assert dcf["C54"].value == "=SUM(K6:K10)+C48*C45"
    assert dcf["C49"].value == "='Stage1_QoE_NWC_&_Forensics'!C15"
    diluted_shares_column = next(
        get_column_letter(column)
        for column in range(1, sec.max_column + 1)
        if sec.cell(5, column).value == "DilutedShares"
    )
    assert dcf["C50"].value == f"='SEC_Primary_Financials_&_Peers'!{diluted_shares_column}11"
    operating_nwc_column = next(
        get_column_letter(column)
        for column in range(1, sec.max_column + 1)
        if sec.cell(15, column).value == "OperatingNWC"
    )
    assert dcf["V6"].value == f"=U6-'SEC_Primary_Financials_&_Peers'!{operating_nwc_column}23"
    control = wb["Deal_Control_&_Exec_Summary"]
    assert abs(control["B24"].value - RESULT["stage1"]["effective_tax_rate"]) < 1e-10
    expected_da_rate = (
        RESULT["stage1"]["reported_ebitda"] - RESULT["stage1"]["reported_ebit"]
    ) / float(RESULT["valuation"]["peer_comps"].loc[
        RESULT["valuation"]["peer_comps"]["Ticker"] == "LEA", "Revenue"
    ].iloc[0])
    assert abs(control["B29"].value - expected_da_rate) < 1e-10
    assert control["B38"].value == 0.24
    assert dcf["C60"].value == "=(C58-C49)/C50"
    stage1_sheet=wb["Stage1_QoE_NWC_&_Forensics"]
    assert "B$19" in stage1_sheet["C13"].value
    assert "MEDIAN" in stage1_sheet["C13"].value
    assert dcf["B6"].value.startswith("='SEC_Primary_Financials_&_Peers'!")
    assert dcf["C7"].value == (
        "=B7*('Deal_Control_&_Exec_Summary'!$B$23+0.2%*(A7-1))"
    )
    assert dcf["P6"].value == "=M6-N6-O6"
    assert dcf["W6"].value == "=P6+L6-V6"
    assert dcf["J6"].value == "=G6-(H6+I6)"
    assert dcf["F48"].value.startswith("=")

    stage3=wb["Stage3_Exit_Recap_&_Waterfall"]
    assert stage3["A30"].value == "Total Distributable Exit Equity"
    assert "C30" in stage3["C45"].value
    assert stage3["C30"].value is not None
    assert stage3["C25"].value == "=C21*4.5"
    assert stage3["C38"].value == "=R6"
    assert stage3["C41"].value == "=U6"
    assert stage3["J6"].value == "=MAX(F6-I6,0)"
    assert all(stage3[f"J{row}"].value == f"=MAX(F{row}-I{row},0)" for row in (7, 8))
    assert all(stage3[f"J{row}"].value == f"=MAX(E{row}-I{row},0)" for row in range(14, 18))
    assert stage3["C27"].value == (
        "='Stage2_Comps_&_PE_LBO'!T25+C26+"
        "C26*('Deal_Control_&_Exec_Summary'!B9+3.75%)*2"
    )
    assert dcf["F45"].value == "='Deal_Control_&_Exec_Summary'!B34+1.25%"
    impairment_formula = stage1_sheet["B8"].value
    assert impairment_formula.startswith("=(MAX(") and "))*'Deal_Control_&_Exec_Summary'!$B$16" in impairment_formula
    stage2_lbo=wb["Stage2_Comps_&_PE_LBO"]
    assert stage2_lbo["C5"].value == "=C8+C11+C12+C13"
    assert stage2_lbo["C10"].value == "=C9"
    assert stage2_lbo["C14"].value == "=C5-C9"
    assert stage2_lbo["A32"].value == "NWC True-Up Credit"
    assert stage2_lbo["C33"].value == "=-(C11+C12)"
    assert stage2_lbo["C34"].value == "=SUM(C29:C33)-(C18-C14)"
    assert stage2_lbo["W21"].value == "=B21-V21-C21-U21-H21-AA21"
    assert stage2_lbo["X21"].value == "=G21*0%"
    assert "MAX($C$6*25%-D21,0)" in stage2_lbo["Y21"].value
    assert "G21*10%" in stage2_lbo["H21"].value
    assert stage2_lbo["AA20"].value == "RCF Commitment Fee"
    assert stage2_lbo["V21"].value.endswith("-AA21,0)*'Deal_Control_&_Exec_Summary'!$B$38")
    assert stage2_lbo["Y20"].value == "RCF Draw"
    assert stage2_lbo["Y21"].value.startswith("=MIN(MAX(")
    assert stage2_lbo["Z20"].value == "TLA Sweep"
    assert stage2_lbo["Z21"].value.startswith("=MIN(MAX(")
    assert stage2_lbo["B41"].value.startswith("=POWER(")
    assert wb["Stage2_3Statement_&_DCF"]["C58"].value == (
        "=(C57+'Stage2_Comps_&_PE_LBO'!C9-'Stage2_Comps_&_PE_LBO'!C13-"
        "'Stage2_Comps_&_PE_LBO'!C12)/(1+1.5%)"
    )
    for cell in ("D11","E11","B29","C29"):
        comment=sec[cell].comment
        assert comment is not None
        assert all(token in comment.text for token in ("CIK", "Accession Number", "Filing Date", "XBRL tag"))
    assert "NASDAQ Consolidated Tape" in sec["I29"].comment.text
    assert wb["Stage1_QoE_NWC_&_Forensics"]["A19"].value.startswith("Accounting Forensics")
    assert wb["Stage1_QoE_NWC_&_Forensics"]["B21"].value is not None


def test_v2_controls_sensitivities_and_no_net_irr_haircut():
    app_text=Path("app.py").read_text(encoding="utf-8")
    assert app_text.count("st.sidebar.expander(")==4
    assert 'st.sidebar.button("Reset all controls"' in app_text
    assert '"symbol": "diamond"' in app_text
    assert "0.94" not in app_text and "94%" not in app_text

    wb=load_workbook(RESULT["excel"],data_only=False)
    formulas=[
        str(cell.value) for ws in wb for row in ws.iter_rows() for cell in row
        if cell.data_type=="f"
    ]
    assert len(formulas)>=600
    assert not any("94%" in formula or "*0.94" in formula for formula in formulas)
    assert "net_irr" not in RESULT["lbo"]
    assert "net_moic" not in RESULT["lbo"]
    assert wb["Stage2_3Statement_&_DCF"]["E38"].value=="Live WACC Build"
    assert "CFADS" in [
        wb["Stage2_Comps_&_PE_LBO"].cell(20,column).value
        for column in range(1,25)
    ]
    assert wb["Stage3_Exit_Recap_&_Waterfall"]["C61"].value=="=C60>=18%"
    assert "XIRR(" in wb["Stage3_Exit_Recap_&_Waterfall"]["C8"].value


def test_cik_parity_and_spy_source_directory():
    manifest=pd.read_csv("data/raw/sec_filing_manifest.csv",dtype={"CIK":str})
    readme=Path("README.md").read_text(encoding="utf-8")
    documented=dict(re.findall(r"^\|\s*([A-Z]+)\s*\|\s*(\d{10})\s*\|",readme,re.MULTILINE))
    for ticker,group in manifest.groupby("Ticker"):
        assert documented[ticker]==str(group["CIK"].iloc[0]).zfill(10)
    assert documented["SPY"]=="0000884394"
    wb=load_workbook(RESULT["excel"],data_only=False)
    source=wb["Source_Directory"]
    spy_rows=[
        row for row in source.iter_rows(min_row=4)
        if row[0].value=="SPY"
    ]
    assert len(spy_rows)==1
    assert spy_rows[0][1].value=="0000884394"
    assert spy_rows[0][3].value=="data/raw/spy_historical_closes_2y.csv"
    assert "benchmark" in str(spy_rows[0][2].value).lower()


def test_standalone_quarter_revenue_and_net_debt_deduction():
    annual=pd.read_csv("data/raw/lea_annual_sec_5yr.csv")
    quarterly=pd.read_csv("data/raw/lea_quarterly_nwc_8q.csv")
    fy2025=float(annual.loc[annual["Fiscal_Year"]==2025,"Revenue"].iloc[0])
    assert quarterly["Revenue"].lt(10000).all()
    assert abs(quarterly["Revenue"].tail(4).sum()-fy2025)/fy2025<0.01
    valuation=RESULT["valuation"]
    prices=valuation["ev_ebitda_comp_price_range"]
    assert 80<=prices["Median"]<=175
    comp_ebitda_quantiles=[
        valuation["comp_multiples"]["EV_LTM_EBITDA"].loc[q] for q in (0.25,0.5,0.75)
    ]
    assert 2.5 < comp_ebitda_quantiles[0] < comp_ebitda_quantiles[1] < comp_ebitda_quantiles[2] < 25
    assert "LBO Ability-to-Pay (20% IRR)" in valuation["football_field"]
    implied=valuation["lbo_ability_to_pay"]["implied_share_price"]
    assert implied>0
    ability_lbo=run_lbo(
        RESULT["stage1"], valuation,
        entry_multiple=valuation["lbo_ability_to_pay"]["entry_multiple"],
        leverage_turns=4.75, exit_multiple=6.5, sofr=valuation["sofr"],
    )
    assert abs(ability_lbo["gross_irr"]-0.20)<1e-8


def test_year5_base_lbo_reconciles_to_secondary_buyout():
    lbo=RESULT["lbo"]
    schedule=lbo["schedule"]
    year5=schedule.loc[schedule["Year"]==5].iloc[0]
    assert len(schedule)==6
    assert abs(lbo["exit_equity"]-(year5["EBITDA"]*lbo["exit_multiple"]-year5["NetDebt"]))<0.01
    assert abs(lbo["gross_irr"]-((lbo["exit_equity"]/lbo["sponsor_entry"])**(1/5)-1))<1e-10
    sbo=RESULT["stage3"]["exits"]["Secondary Buyout"]
    assert abs((lbo["exit_equity"]-sbo["NetExitEquity"])-lbo["exit_enterprise_value"]*0.015)<0.01


def test_annual_ltm_and_exit_rankings():
    annual=pd.read_csv("data/raw/lea_annual_sec_5yr.csv")
    fy2025=annual.loc[annual["Fiscal_Year"]==2025,"Revenue"].iloc[0]
    assert fy2025>=20000
    assert RESULT["valuation"]["cases"]["Base"]["Revenue"].iloc[0]>=20000
    trade=RESULT["stage3"]["exits"]["Strategic Trade Sale"]["GrossIRR"]
    sbo=RESULT["stage3"]["exits"]["Secondary Buyout"]["GrossIRR"]
    assert trade>sbo
    timing=pd.DataFrame(RESULT["stage3"]["timing"])
    assert timing.loc[timing["HoldYear"]==6,"MOIC"].iloc[0] != timing.loc[timing["HoldYear"]==5,"MOIC"].iloc[0]
    wf=RESULT["stage3"]["waterfall"]
    assert abs(wf["LP_Return_Capital"]+wf["LP_Preferred"]+wf["LP_Residual"]-wf["LP"])<0.01
    lp_gp_profit=wf["Distributable_After_Management"]-wf["LP_Invested_Capital"]
    assert lp_gp_profit>0
    assert abs(wf["GP_Carry"]/lp_gp_profit-0.20)<1e-4
    profit=max(wf["LP"]+wf["GP_Carry"]+wf["Management_Rollover_and_MIP"]-RESULT["lbo"]["sponsor_entry"],0)
    assert wf["Management_MIP"]>=0.05*profit


def test_manifest_has_real_records_only():
    manifest=pd.read_csv("data/raw/sec_filing_manifest.csv")
    text=manifest.to_csv(index=False)
    assert "SEC submissions API" not in text
    assert "Latest available" not in text
    assert "0000026984" not in text
    assert "0000579150" not in text
    assert set(manifest["Ticker"].unique())>= {"LEA","ADNT","APTV","ALV","BWA","DAN","VC","GNTX"}
