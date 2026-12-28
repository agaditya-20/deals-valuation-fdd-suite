"""Primary-source SEC EDGAR ingestion; no synthetic SEC fallback data."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import requests

from config import ALL_TICKERS, DATA_RAW_DIR, DATA_SEC_CACHE_DIR, SEC_RATE_LIMIT_SECONDS, SEC_USER_AGENT


TAG_PRIORITY = {
    "Revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
    "EBIT": ["OperatingIncomeLoss", "IncomeLossFromContinuingOperationsBeforeInterestExpenseInterestIncomeIncomeTaxesExtraordinaryItemsNoncontrollingInterestsNet", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"],
    "DA": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "Depreciation", "AmortizationOfIntangibleAssets"],
    "Restructuring": ["RestructuringCharges", "RestructuringSettlementAndImpairmentProvisions"],
    "SBC": ["ShareBasedCompensation", "ShareBasedCompensationArrangementByShareBasedPaymentAward"],
    "LeaseLiability": ["OperatingLeaseLiability", "FinanceLeaseLiability", "LeaseLiability"],
    "PensionLiability": ["DefinedBenefitPlanAmountsRecognizedInBalanceSheet", "PensionAndOtherPostretirementBenefits"],
    "LongTermDebt": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
    "ShortTermDebt": ["ShortTermBorrowings", "DebtCurrent"],
    "DilutedShares": ["WeightedAverageNumberOfDilutedSharesOutstanding"],
    "Cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "AR": ["AccountsReceivableNetCurrent", "AccountsReceivableNet"],
    "Inventory": ["InventoryNet"],
    "Prepaids": ["PrepaidExpenseAndOtherAssetsCurrent", "PrepaidExpenseCurrent", "OtherAssetsCurrent"],
    "AP": ["AccountsPayableCurrent"],
    "AccruedLiabilities": ["AccruedLiabilitiesCurrent", "AccruedLiabilitiesAndOtherLiabilities"],
    "OtherCurrentLiabilities": ["OtherLiabilitiesCurrent", "OtherCurrentLiabilities"],
    "Capex": ["PaymentsToAcquireProductiveAssets", "PaymentsToAcquirePropertyPlantAndEquipment"],
    "CFO": ["NetCashProvidedByUsedInOperatingActivities"],
    "NetIncome": ["NetIncomeLoss"],
    "TotalAssets": ["Assets"],
    "TotalLiabilities": ["Liabilities"],
    "Equity": ["StockholdersEquity"],
}


def _get(url: str) -> dict:
    response = requests.get(url, headers={"User-Agent": SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"}, timeout=30)
    response.raise_for_status()
    time.sleep(SEC_RATE_LIMIT_SECONDS)
    return response.json()


def resolve_ticker_map(refresh: bool = False) -> dict[str, str]:
    path = DATA_SEC_CACHE_DIR / "company_tickers.json"
    if path.exists() and not refresh:
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = _get("https://www.sec.gov/files/company_tickers.json")
        path.write_text(json.dumps(data), encoding="utf-8")
    result = {}
    for item in data.values():
        ticker = str(item["ticker"]).upper()
        result[ticker] = f"{int(item['cik_str']):010d}"
    missing = set(ALL_TICKERS) - set(result)
    if missing:
        raise RuntimeError(f"SEC ticker map missing: {sorted(missing)}")
    return result


def fetch_companyfacts(ticker: str, cik_map: dict[str, str], refresh: bool = False) -> dict:
    cik = cik_map[ticker]
    path = DATA_SEC_CACHE_DIR / f"{ticker}_companyfacts.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    data = _get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def fetch_submissions(ticker: str, cik_map: dict[str, str], refresh: bool = False) -> dict:
    cik = cik_map[ticker]
    path = DATA_SEC_CACHE_DIR / f"{ticker}_submissions.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    data = _get(f"https://data.sec.gov/submissions/CIK{cik}.json")
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def _first_tag_value(units: dict, tags: list[str], end: str | None = None, fy: int | None = None,
                     forms: tuple[str, ...] = ("10-K",)) -> float | None:
    for tag in tags:
        fact = units.get(tag)
        if not fact:
            continue
        for unit_entries in fact.get("units", {}).values():
            candidates = []
            for row in unit_entries:
                if row.get("form") not in forms:
                    continue
                if end is not None and row.get("end") != end:
                    continue
                if fy is not None and row.get("fy") != fy:
                    continue
                if "val" in row:
                    candidates.append((row.get("filed", ""), float(row["val"])))
            if candidates:
                return max(candidates, key=lambda x: x[0])[1]
    return None


def _annual_frame(facts: dict, years: int = 6) -> pd.DataFrame:
    units = facts.get("facts", {}).get("us-gaap", {})
    revenue_rows = []
    for tag in TAG_PRIORITY["Revenue"]:
        fact = units.get(tag)
        if not fact:
            continue
        for entries in fact.get("units", {}).values():
            for row in entries:
                if row.get("form") == "10-K" and row.get("fy") and "val" in row:
                    revenue_rows.append((int(row["fy"]), row["val"], row.get("filed", "")))
    unique_years = sorted(set(y for y, _, _ in revenue_rows), reverse=True)[:years]
    rows = []
    for year in sorted(unique_years):
        row = {"Fiscal_Year": year}
        for name, tags in TAG_PRIORITY.items():
            row[name] = _first_tag_value(units, tags, fy=year)
        if row.get("TotalLiabilities") is None and row.get("TotalAssets") is not None and row.get("Equity") is not None:
            row["TotalLiabilities"] = row["TotalAssets"] - row["Equity"]
        revenue = row["Revenue"]
        ebitda = (row["EBIT"] or 0) + (row["DA"] or 0)
        row["ReportedEBITDA"] = ebitda
        rows.append(row)
    frame = pd.DataFrame(rows)
    required = ["Fiscal_Year", "Revenue", "EBIT", "DA", "NetIncome", "CFO", "TotalAssets", "TotalLiabilities", "Equity", "DilutedShares"]
    missing = [c for c in required if c not in frame or frame[c].isna().all()]
    if missing:
        raise RuntimeError(f"SEC annual extraction missing required fields: {missing}")
    return frame


def _quarterly_frame(facts: dict, quarters: int = 8) -> pd.DataFrame:
    units = facts.get("facts", {}).get("us-gaap", {})
    dates = set()
    for tag in ["AccountsReceivableNetCurrent", "AccountsReceivableNet"]:
        fact = units.get(tag)
        if fact:
            for entries in fact.get("units", {}).values():
                for row in entries:
                    if row.get("form") in ("10-Q", "10-K") and row.get("end"):
                        dates.add(row["end"])
    rows = []
    for end in sorted(dates)[-quarters:]:
        row = {"Quarter": end}
        for name, tags in TAG_PRIORITY.items():
            row[name] = _first_tag_value(units, tags, end=end, forms=("10-Q", "10-K"))
        ar = row.get("AR") or 0
        inventory = row.get("Inventory") or 0
        prepaids = row.get("Prepaids") or 0
        ap = row.get("AP") or 0
        accrued = row.get("AccruedLiabilities") or 0
        other_liab = row.get("OtherCurrentLiabilities") or 0
        row["OperatingNWC"] = ar + inventory + prepaids - ap - accrued - other_liab
        rows.append(row)
    frame = pd.DataFrame(rows)
    if len(frame) < quarters:
        raise RuntimeError(f"SEC quarterly extraction returned {len(frame)} quarters; expected {quarters}")
    return frame


def build_primary_extracts(refresh: bool = False) -> dict[str, pd.DataFrame]:
    cik_map = resolve_ticker_map(refresh)
    annual_lea = None
    quarterly_lea = None
    peers = []
    manifest = []

    for ticker in ALL_TICKERS:
        facts = fetch_companyfacts(ticker, cik_map, refresh)
        submissions = fetch_submissions(ticker, cik_map, refresh)
        if ticker == "LEA":
            annual_lea = _annual_frame(facts, 6)
            quarterly_lea = _quarterly_frame(facts, 8)

        units = facts.get("facts", {}).get("us-gaap", {})
        latest_end = submissions.get("filings", {}).get("recent", {}).get("reportDate", [None])[0]
        revenue = _first_tag_value(units, TAG_PRIORITY["Revenue"], forms=("10-K", "10-Q"))
        ebit = _first_tag_value(units, TAG_PRIORITY["EBIT"], forms=("10-K", "10-Q"))
        da = _first_tag_value(units, TAG_PRIORITY["DA"], forms=("10-K", "10-Q"))
        ni = _first_tag_value(units, TAG_PRIORITY["NetIncome"], forms=("10-K", "10-Q"))
        cash = _first_tag_value(units, TAG_PRIORITY["Cash"], forms=("10-K", "10-Q"))
        short_debt = _first_tag_value(units, TAG_PRIORITY["ShortTermDebt"], forms=("10-K", "10-Q")) or 0
        long_debt = _first_tag_value(units, TAG_PRIORITY["LongTermDebt"], forms=("10-K", "10-Q")) or 0
        lease = _first_tag_value(units, TAG_PRIORITY["LeaseLiability"], forms=("10-K", "10-Q")) or 0
        shares = _first_tag_value(units, TAG_PRIORITY["DilutedShares"], forms=("10-K", "10-Q"))
        peers.append({"Ticker": ticker, "Revenue": revenue, "EBITDA": (ebit or 0)+(da or 0),
                      "EBIT": ebit, "NetIncome": ni, "Cash": cash or 0,
                      "TotalDebt": short_debt+long_debt+lease, "LeaseLiabilities": lease,
                      "DilutedShares": shares})

        recent = submissions.get("filings", {}).get("recent", {})
        for form, accession, filed, period in zip(recent.get("form", []), recent.get("accessionNumber", []),
                                                   recent.get("filingDate", []), recent.get("reportDate", [])):
            if form in ("10-K", "10-Q"):
                manifest.append({"Ticker": ticker, "Company_Name": facts.get("entityName", ticker),
                                 "CIK": cik_map[ticker], "Form_Type": form, "Accession_Number": accession,
                                 "Filing_Date": filed, "Fiscal_Period_End": period,
                                 "Key_XBRL_Tags": "|".join(sum(TAG_PRIORITY.values(), []))})

    if annual_lea is None or quarterly_lea is None:
        raise RuntimeError("LEA SEC companyfacts extraction failed")
    for frame in (annual_lea, quarterly_lea):
        for col in frame.columns:
            if col not in ("Fiscal_Year", "Quarter", "DilutedShares"):
                frame[col] = pd.to_numeric(frame[col], errors="coerce") / 1_000_000.0
        if "DilutedShares" in frame:
            frame["DilutedShares"] = pd.to_numeric(frame["DilutedShares"], errors="coerce") / 1_000_000.0
    peer_frame = pd.DataFrame(peers)
    for col in peer_frame.columns:
        if col not in ("Ticker", "DilutedShares"):
            peer_frame[col] = pd.to_numeric(peer_frame[col], errors="coerce") / 1_000_000.0
    if "DilutedShares" in peer_frame:
        peer_frame["DilutedShares"] = pd.to_numeric(peer_frame["DilutedShares"], errors="coerce") / 1_000_000.0
    required_peer = ["Revenue", "EBITDA", "EBIT", "NetIncome", "Cash", "TotalDebt", "DilutedShares"]
    if peer_frame[required_peer].isna().any().any():
        missing = peer_frame[peer_frame[required_peer].isna().any(axis=1)]["Ticker"].tolist()
        raise RuntimeError(f"SEC peer extraction missing required fields: {missing}")

    annual_lea.to_csv(DATA_RAW_DIR / "lea_annual_sec_5yr.csv", index=False)
    quarterly_lea.to_csv(DATA_RAW_DIR / "lea_quarterly_nwc_8q.csv", index=False)
    peer_frame.to_csv(DATA_RAW_DIR / "peers_ltm_sec.csv", index=False)
    pd.DataFrame(manifest).to_csv(DATA_RAW_DIR / "sec_filing_manifest.csv", index=False)
    if not manifest or len(pd.DataFrame(manifest)["Accession_Number"].dropna()) < 8:
        raise RuntimeError("SEC filing manifest does not contain sufficient accession numbers")
    return {"annual": annual_lea, "quarterly": quarterly_lea, "peers": peer_frame}
