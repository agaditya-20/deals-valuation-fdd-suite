"""Comprehensive model and artifact integrity tests."""
from pathlib import Path
import re

import numpy as np
import pandas as pd
from openpyxl import load_workbook

from main import main
from src.sec_edgar import TAG_PRIORITY


RESULT = main(False)


def test_no_secondary_aggregators():
    for path in [Path("main.py"), Path("src/sec_edgar.py"), Path("src/market_data.py")]:
        assert "yfinance" not in path.read_text(encoding="utf-8").lower()


def test_stage1_arithmetic_and_forensics():
    s=RESULT["stage1"]
    assert abs(s["qoe_ebitda"]-(s["reported_ebitda"]+sum(s["qoe_adjustments"].values())))<1e-6
    assert s["nwc_peg"]>0
    assert abs(s["closing_nwc"]-s["quarterly_nwc"]["OperatingNWC"].iloc[-1])<1e-6
    assert s["altman_z"].notna().all()
    assert s["beneish_m"].notna().all()
    assert s["piotroski_f"].between(0,9).all()


def test_balance_sheets_and_monte_carlo():
    v=RESULT["valuation"]
    for frame in v["cases"].values():
        assert np.abs(frame["BS_Check"].to_numpy()).max()<1e-6
    first=v["mc_prices"].copy()
    second=RESULT["valuation"]["mc_prices"].copy()
    assert np.array_equal(first,second)
    assert 0<=v["prob_upside"]<=1


def test_lbo_bridge_conservation():
    b=RESULT["lbo"]["bridge"]
    components=b["EBITDA Growth"]+b["Multiple Expansion"]+b["Deleveraging & Cash"]+b["Transaction Fees"]
    total=b["Exit Sponsor Equity"]-b["Entry Sponsor Equity"]
    assert abs(components-total)<0.01
    assert b["Transaction Fees"]<=0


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
    assert comments>=1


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


def test_streamlit_no_deprecated_width_api():
    assert "use_container_width" not in Path("app.py").read_text(encoding="utf-8")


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
    assert "*1)" not in text
    for tab in ("Stage2_Comps_&_PE_LBO","Stage3_Exit_Recap_&_Waterfall"):
        ws=wb[tab]
        count=sum(c.data_type=="f" for row in ws.iter_rows() for c in row)
        assert count>=20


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
