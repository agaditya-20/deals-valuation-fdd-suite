"""Run the complete primary-source deals, valuation and FDD pipeline."""
from __future__ import annotations

import argparse

import pandas as pd

from src.sec_edgar import build_primary_extracts
from src.market_data import fetch_fred_rates, fetch_nasdaq_primary
from src.stage1_fdd import run_stage1
from src.stage2_valuation import run_stage2
from src.stage2_lbo import run_lbo
from src.stage3_exit import run_stage3
from src.plotting import generate_charts
from src.reporting_excel import build_excel
from src.reporting_pdf import build_pdf


def _latest_fred_rate(fred: pd.DataFrame, series: str, fallback: float) -> float:
    if fred.empty:
        return fallback
    data = fred.copy()
    if "Series" in data.columns:
        data = data.loc[data["Series"].astype(str).str.upper().eq(series)]
    if series not in data.columns:
        return fallback
    data[series] = pd.to_numeric(data[series], errors="coerce")
    data = data.loc[data[series].notna()]
    if data.empty:
        return fallback
    date_column = next(
        (column for column in ("observation_date", "Date", "date") if column in data.columns),
        None,
    )
    if date_column is not None:
        data = data.sort_values(date_column)
    rate = float(data[series].iloc[-1])
    return rate / 100 if abs(rate) > 1 else rate


def main(refresh: bool = False) -> dict:
    sec = build_primary_extracts(refresh)
    fred = fetch_fred_rates(refresh)
    quotes = fetch_nasdaq_primary(refresh)
    rf = _latest_fred_rate(fred, "DGS10", 0.0425)
    sofr = _latest_fred_rate(fred, "SOFR", 0.0365)
    stage1 = run_stage1(sec["annual"], sec["quarterly"])
    quote = quotes.loc[quotes["Ticker"]=="LEA"].iloc[0]
    sec["peers"] = sec["peers"].merge(
        quotes[["Ticker","ClosingPrice"]].rename(columns={"ClosingPrice":"MarketPrice"}),
        on="Ticker", how="left"
    )
    sec["peers"]["MarketCap"] = sec["peers"]["MarketPrice"] * sec["peers"]["DilutedShares"]
    valuation = run_stage2(stage1, sec["peers"], quote, rf=rf, sofr=sofr)
    lbo = run_lbo(stage1, valuation, sofr=sofr, fred=fred)
    stage3 = run_stage3(lbo)
    figures = generate_charts(stage1, valuation, lbo, stage3)
    excel = build_excel(stage1, valuation, lbo, stage3, sec["annual"], sec["quarterly"], sec["peers"])
    pdf = build_pdf(stage1, valuation, lbo, stage3, figures)
    print(f"QoE EBITDA: ${stage1['qoe_ebitda']:,.1f}M")
    print(f"DCF Range: ${valuation['price_pgm']:,.2f}-${valuation['price_mult']:,.2f}")
    print(f"Base LBO: {lbo['gross_irr']:.1%} IRR / {lbo['gross_moic']:.2f}x MOIC")
    print(f"Recommended Exit: Strategic Trade Sale")
    print(f"Excel: {excel}")
    print(f"PDF: {pdf}")
    return {"stage1":stage1,"valuation":valuation,"lbo":lbo,"stage3":stage3,
            "figures":figures,"excel":excel,"pdf":pdf,"fred":fred,"quotes":quotes}


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--refresh",action="store_true")
    args=parser.parse_args()
    main(args.refresh)
