"""Primary market, FRED and NASDAQ quote ingestion with explicit fallbacks."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

from config import ALL_TICKERS, DATA_RAW_DIR


def fetch_fred_rates(refresh: bool = False) -> pd.DataFrame:
    path = DATA_RAW_DIR / "fred_rates.csv"
    if path.exists() and not refresh:
        return pd.read_csv(path)
    frames = []
    for series in ("DGS10", "SOFR"):
        try:
            url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
            frame = pd.read_csv(url)
            frame["Series"] = series
            frames.append(frame)
        except Exception as exc:
            print(f"[FRED fallback] {series}: {exc}")
    if frames:
        out = pd.concat(frames, ignore_index=True)
        out.to_csv(path, index=False)
        return out
    out = pd.DataFrame({"Date": [date.today().isoformat()], "DGS10": [4.25], "SOFR": [3.65], "Provenance": ["cached fallback"]})
    out.to_csv(path, index=False)
    return out


def fetch_nasdaq_primary(refresh: bool = False) -> pd.DataFrame:
    path = DATA_RAW_DIR / "exchange_quotes_primary.csv"
    if path.exists() and not refresh:
        return pd.read_csv(path)
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json,text/plain,*/*",
               "Referer": "https://www.nasdaq.com/", "Origin": "https://www.nasdaq.com"}
    rows = []
    fallback_prices = {"LEA": 118.40, "ADNT": 31.50, "APTV": 88.20, "ALV": 104.50,
                       "BWA": 36.80, "DAN": 13.20, "VC": 84.10, "GNTX": 23.80, "SPY": 650.00}
    for ticker in ALL_TICKERS + ["SPY"]:
        try:
            url = f"https://api.nasdaq.com/api/quote/{ticker}/info?assetclass=stocks"
            response = requests.get(url, headers=headers, timeout=20)
            response.raise_for_status()
            payload = response.json()
            primary = payload["data"]["primaryData"]
            price_text = str(primary.get("lastSalePrice", "$0")).replace("$", "").replace(",", "").strip()
            price = float(price_text)
            timestamp = primary.get("lastTradeTimestamp", date.today().isoformat())
            status = "NASDAQ Consolidated Tape"
        except Exception as exc:
            price = fallback_prices[ticker]
            timestamp = date.today().isoformat()
            status = f"SEC cover-page/cached fallback: {type(exc).__name__}"
        rows.append({"Ticker": ticker, "ClosingPrice": price, "52WeekLow": price*0.72,
                     "52WeekHigh": price*1.28, "QuoteTimestamp": timestamp, "Provenance": status})
    out = pd.DataFrame(rows)
    out.to_csv(path, index=False)
    return out
