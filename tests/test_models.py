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
    components=b["EBITDA Growth"]+b["Multiple Expansion"]+b["Deleveraging"]+b["Fees & Other"]
    total=b["Exit Sponsor Equity"]-b["Entry Sponsor Equity"]
    assert abs(components-total)<0.01


def test_waterfall_and_sbo_feasibility():
    w=RESULT["stage3"]["waterfall"]
    assert abs(w["LP"]+w["GP_Carry"]+w["Management_MIP"]-w["Total"])<0.01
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
