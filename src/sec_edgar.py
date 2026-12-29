"""Primary-source SEC EDGAR ingestion; no synthetic SEC fallback data."""
from __future__ import annotations

import json
import time

import pandas as pd
import requests

from config import ALL_TICKERS, DATA_RAW_DIR, DATA_SEC_CACHE_DIR, SEC_RATE_LIMIT_SECONDS, SEC_USER_AGENT


TAG_PRIORITY = {
    "Revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
    "EBIT": ["OperatingIncomeLoss", "IncomeLossFromContinuingOperationsBeforeInterestExpenseInterestIncomeIncomeTaxesExtraordinaryItemsNoncontrollingInterestsNet", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"],
    "DA": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "Depreciation", "AmortizationOfIntangibleAssets"],
    "GrossProfit": ["GrossProfit"],
    "CostOfRevenue": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsAndServicesSoldExcludingDepreciationDepletionAndAmortization"],
    "SGA": ["SellingGeneralAndAdministrativeExpense"],
    "InterestExpense": ["InterestExpenseNonoperating", "InterestAndDebtExpense"],
    "IncomeTaxExpense": ["IncomeTaxExpenseBenefit"],
    "Restructuring": ["RestructuringCharges"],
    "RestructuringAndImpairment": ["RestructuringCostsAndAssetImpairmentCharges",
                                   "RestructuringSettlementAndImpairmentProvisions"],
    "RestructuringCashPayments": ["PaymentsForRestructuring"],
    "ImpairmentHeldForUse": ["ImpairmentOfLongLivedAssetsHeldForUse"],
    "ImpairmentDisposed": ["ImpairmentOfLongLivedAssetsToBeDisposedOf"],
    "OtherAssetImpairment": ["OtherAssetImpairmentCharges"],
    "SBC": ["ShareBasedCompensation", "ShareBasedCompensationArrangementByShareBasedPaymentAward"],
    "LeaseLiability": ["OperatingLeaseLiability", "FinanceLeaseLiability", "LeaseLiability"],
    "PensionLiability": ["DefinedBenefitPlanAmountsRecognizedInBalanceSheet",
                        "PensionAndOtherPostretirementBenefits",
                        "DefinedBenefitPlanAccumulatedBenefitObligation"],
    "LongTermDebt": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
    "ShortTermDebt": ["ShortTermBorrowings", "DebtCurrent"],
    "DilutedShares": ["WeightedAverageNumberOfDilutedSharesOutstanding"],
    "Cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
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
    "CurrentAssets": ["AssetsCurrent"],
    "CurrentLiabilities": ["LiabilitiesCurrent"],
    "RetainedEarnings": ["RetainedEarningsAccumulatedDeficit"],
    "PPENet": ["PropertyPlantAndEquipmentNet"],
    "Equity": ["StockholdersEquity"],
}

ANNUAL_FLOW_FIELDS = {
    "Revenue", "EBIT", "DA", "GrossProfit", "CostOfRevenue", "SGA", "InterestExpense",
    "IncomeTaxExpense", "Restructuring", "RestructuringAndImpairment",
    "RestructuringCashPayments", "ImpairmentHeldForUse", "ImpairmentDisposed",
    "OtherAssetImpairment", "SBC", "Capex", "CFO", "NetIncome",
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
                     forms: tuple[str, ...] = ("10-K",), annual_duration: bool = False) -> float | None:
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
                if annual_duration:
                    if not row.get("start"):
                        continue
                    from datetime import date
                    duration = (date.fromisoformat(row["end"]) - date.fromisoformat(row["start"])).days + 1
                    if not 350 <= duration <= 370:
                        continue
                if "val" in row:
                    candidates.append((row.get("filed", ""), float(row["val"])))
            if candidates:
                return max(candidates, key=lambda x: x[0])[1]
    return None


def _annual_frame(facts: dict, years: int = 6) -> pd.DataFrame:
    units = facts.get("facts", {}).get("us-gaap", {})
    revenue_rows = []
    from datetime import date
    for tag in TAG_PRIORITY["Revenue"]:
        fact = units.get(tag)
        if not fact:
            continue
        for entries in fact.get("units", {}).values():
            for row in entries:
                if row.get("form") == "10-K" and row.get("start") and row.get("end") and "val" in row:
                    start = date.fromisoformat(row["start"])
                    end = date.fromisoformat(row["end"])
                    duration = (end-start).days
                    if 350 <= duration <= 370:
                        revenue_rows.append((int(end.year), float(row["val"]), row.get("filed", ""), row["end"]))
    unique_rows = {}
    for fiscal_year, value, filed, end in revenue_rows:
        key = fiscal_year
        if key not in unique_rows or filed > unique_rows[key][1]:
            unique_rows[key] = (value, filed, end)
    unique_years = sorted(unique_rows, reverse=True)[:years]
    rows = []
    for year in sorted(unique_years):
        end = unique_rows[year][2]
        row = {"Fiscal_Year": year, "Fiscal_Period_End": end}
        for name, tags in TAG_PRIORITY.items():
            row[name] = _first_tag_value(
                units, tags, end=end, forms=("10-K",), annual_duration=name in ANNUAL_FLOW_FIELDS
            )
            if row[name] is None:
                row[name] = _first_tag_value(
                    units, tags, fy=year, forms=("10-K",), annual_duration=name in ANNUAL_FLOW_FIELDS
                )
        impairment_values = [
            row.get(field) for field in ("ImpairmentHeldForUse", "ImpairmentDisposed", "OtherAssetImpairment")
            if row.get(field) is not None
        ]
        if impairment_values:
            row["Impairment"] = sum(impairment_values)
        if row.get("RestructuringAndImpairment") is not None:
            impairment_components = sum(
                row.get(field) or 0
                for field in ("ImpairmentHeldForUse", "ImpairmentDisposed", "OtherAssetImpairment")
            )
            if row.get("Restructuring") is None:
                row["Restructuring"] = max(row["RestructuringAndImpairment"] - impairment_components, 0)
        if row.get("GrossProfit") is None and row.get("CostOfRevenue") is not None:
            row["GrossProfit"] = row["Revenue"] - row["CostOfRevenue"]
        if row.get("TotalLiabilities") is None and row.get("TotalAssets") is not None and row.get("Equity") is not None:
            row["TotalLiabilities"] = row["TotalAssets"] - row["Equity"]
        ebitda = (row["EBIT"] or 0) + (row["DA"] or 0)
        row["ReportedEBITDA"] = ebitda
        rows.append(row)
    frame = pd.DataFrame(rows)
    required = ["Fiscal_Year", "Revenue", "EBIT", "DA", "NetIncome", "TotalAssets", "TotalLiabilities", "Equity", "DilutedShares"]
    missing = [c for c in required if c not in frame or frame[c].isna().all()]
    if missing:
        raise RuntimeError(f"SEC annual extraction missing required fields: {missing}")
    return frame


def _quarterly_frame(facts: dict, quarters: int = 8) -> pd.DataFrame:
    units = facts.get("facts", {}).get("us-gaap", {})
    from datetime import date
    observations: dict[str, list[tuple[int, float, str, str, str]]] = {}
    for tag in TAG_PRIORITY["Revenue"]:
        fact = units.get(tag)
        if fact:
            for entries in fact.get("units", {}).values():
                for row in entries:
                    if row.get("form") not in ("10-Q", "10-K") or not row.get("start") or not row.get("end") or "val" not in row:
                        continue
                    duration = (date.fromisoformat(row["end"]) - date.fromisoformat(row["start"])).days + 1
                    if 75 <= duration <= 105 or 150 <= duration <= 200 or 240 <= duration <= 290 or 350 <= duration <= 370:
                        observations.setdefault(row["end"], []).append(
                            (duration, float(row["val"]), row.get("filed", ""), row["start"], tag)
                        )

    cumulative: dict[str, tuple[float, str]] = {}
    standalone: dict[str, tuple[float, str]] = {}
    for end, rows in observations.items():
        direct = [row for row in rows if 75 <= row[0] <= 105 and row[3][:4] == end[:4]]
        if direct:
            row = max(direct, key=lambda item: (item[2], -TAG_PRIORITY["Revenue"].index(item[4])))
            standalone[end] = (row[1], row[4])
        ytd = [row for row in rows if 75 <= row[0] <= 290
               and row[3][:4] == end[:4] and row[3][5:] in ("01-01", "01-02", "01-03", "01-04")]
        if ytd:
            row = max(ytd, key=lambda item: (item[0], item[2], -TAG_PRIORITY["Revenue"].index(item[4])))
            cumulative[end] = (row[1], row[4])

    fiscal_periods: dict[str, tuple[float, str]] = dict(standalone)
    ends_by_year: dict[str, list[str]] = {}
    for end in sorted(cumulative):
        ends_by_year.setdefault(end[:4], []).append(end)
    for year, year_ends in ends_by_year.items():
        prior_ytd = 0.0
        for end in year_ends:
            value, tag = cumulative[end]
            direct = standalone.get(end)
            if direct:
                fiscal_periods[end] = direct
            else:
                fiscal_periods[end] = (value - prior_ytd, tag)
            prior_ytd = value

    for end, rows in observations.items():
        annual = [row for row in rows if 350 <= row[0] <= 370]
        if annual:
            annual_row = max(annual, key=lambda item: (item[2], -TAG_PRIORITY["Revenue"].index(item[4])))
            year = end[:4]
            nine_month_end = max(
                (candidate for candidate, candidate_rows in observations.items()
                 if candidate.startswith(year) and any(240 <= item[0] <= 290 for item in candidate_rows)),
                default=None,
            )
            if nine_month_end:
                fiscal_periods[end] = (annual_row[1] - cumulative[nine_month_end][0], annual_row[4])

    ends = [end for end in sorted(fiscal_periods) if end <= "2025-12-31"][-quarters:]
    rows = []
    for end in ends:
        row = {"Quarter": end, "Revenue": fiscal_periods[end][0]}
        for name, tags in TAG_PRIORITY.items():
            if name == "Revenue":
                continue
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
        annual_peer = _annual_frame(facts, 1)
        latest = annual_peer.iloc[-1]
        peers.append({"Ticker": ticker, "Revenue": latest["Revenue"], "EBITDA": latest["ReportedEBITDA"],
                      "EBIT": latest["EBIT"], "NetIncome": latest["NetIncome"], "Cash": latest["Cash"],
                      "TotalDebt": ((latest.get("ShortTermDebt") or 0)+(latest.get("LongTermDebt") or 0)+(latest.get("LeaseLiability") or 0)),
                      "LeaseLiabilities": latest.get("LeaseLiability") or 0,
                      "DilutedShares": latest["DilutedShares"], "Fiscal_Year": latest["Fiscal_Year"],
                      "Fiscal_Period_End": latest["Fiscal_Period_End"]})

        recent = submissions.get("filings", {}).get("recent", {})
        for form, accession, filed, period in zip(recent.get("form", []), recent.get("accessionNumber", []),
                                                   recent.get("filingDate", []), recent.get("reportDate", [])):
            if form == "10-K" or (ticker == "LEA" and form == "10-Q"):
                manifest.append({"Ticker": ticker, "Company_Name": facts.get("entityName", ticker),
                                 "CIK": cik_map[ticker], "Form_Type": form, "Accession_Number": accession,
                                 "Filing_Date": filed, "Fiscal_Period_End": period,
                                 "Key_XBRL_Tags": "Revenue:Revenues;EBIT:OperatingIncomeLoss;DA:DepreciationDepletionAndAmortization;NetIncome:NetIncomeLoss;Debt:LongTermDebtNoncurrent;Cash:CashAndCashEquivalentsAtCarryingValue"})
                ticker_filings = [item for item in manifest if item["Ticker"] == ticker]
                if ticker != "LEA" or len(ticker_filings) >= 9:
                    break

    if annual_lea is None or quarterly_lea is None:
        raise RuntimeError("LEA SEC companyfacts extraction failed")
    for frame in (annual_lea, quarterly_lea):
        for col in frame.columns:
            if col not in ("Fiscal_Year", "Fiscal_Period_End", "Quarter", "DilutedShares"):
                frame[col] = pd.to_numeric(frame[col], errors="coerce") / 1_000_000.0
        if "DilutedShares" in frame:
            frame["DilutedShares"] = pd.to_numeric(frame["DilutedShares"], errors="coerce") / 1_000_000.0
    peer_frame = pd.DataFrame(peers)
    for col in peer_frame.columns:
        if col not in ("Ticker", "Fiscal_Year", "Fiscal_Period_End", "DilutedShares"):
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
