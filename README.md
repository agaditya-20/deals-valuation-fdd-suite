# Deals, Valuation & FDD Suite — Lear Corporation (NYSE: LEA)

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![SEC EDGAR](https://img.shields.io/badge/Primary-SEC%20EDGAR-12324A)](#primary-data-provenance)
[![Monte Carlo](https://img.shields.io/badge/Monte%20Carlo-5000%20Draws-A855F7)](#deal-headline)
[![Excel](https://img.shields.io/badge/OpenPyXL-7--Tab%20Deal%20Book-4F8A65)](#reproducibility)
[![Streamlit](https://img.shields.io/badge/Streamlit-Interactive%20Deal%20Room-FF4B4B)](#interactive-app)

## Executive Summary

An independent, reproducible buy-side FDD, intrinsic valuation and private-equity exit suite for Lear Corporation (NYSE: LEA). The system links SEC-reported financials to QoE adjustments, 8-quarter operating NWC, a 5-year 3-statement forecast, dual-method DCF, Monte Carlo analysis, 7-peer US GAAP comps, a 4-tranche LBO, 3 exit paths and a European-style distribution waterfall.

## Deal Headline

| KPI | Verified Output |
|---|---:|
| FY2025 SEC Revenue | $23,259.1M |
| QoE-Adjusted EBITDA | $1,393.4M |
| 8-Quarter LTM NWC Peg | $1,113.3M |
| FDD Adjusted Net Debt | $3,614.8M |
| DCF PGM Intrinsic Value | $136.59/share |
| DCF Exit-Multiple Intrinsic Value | $138.33/share |
| 7-Peer SEC EV/EBITDA Median | 7.31x |
| EV/EBITDA Comps Implied Share Price | $78.88–$158.90/share (median $122.62) |
| LBO Ability-to-Pay at 20% Gross IRR | $101.70/share (6.51x entry) |
| Year-5 Base LBO Gross IRR / Gross MOIC | 20.1% / 2.50x |
| Recommended Exit Path | Strategic Trade Sale |

The FDD net-debt bridge uses the FY2025 SEC XBRL accumulated benefit obligation of $678.9M as the pension input. This yields $3,614.8M from the stated debt, lease, pension, trapped-cash and cash components.

Cash-free/debt-free entry uses are $9,239.6M, including the negative $118.8M NWC true-up and $301.3M of fees; initial debt is $6,618.7M and sponsor equity is $2,621.0M. The exact Year-5 equity bridge is EBITDA Growth +$3,512.1M, Multiple Expansion $0.0M, Deleveraging & Cash +$591.4M, NWC True-Up Credit +$118.8M, and Transaction Fees -$301.3M.

The European waterfall allocates $1,037.2M of GP carry from $5,186.1M of LP/GP profit, exactly 20.0%. The regenerated workbook contains 309 live Excel formulas: Executive Summary 6, SEC Financials & Peers 72, Stage 1 9, Stage 2 DCF 33, Stage 2 LBO 136, Stage 3 Exit & Waterfall 53, and Source Directory 0.

## Figures

![QoE and NWC](outputs/figures/stage1_qoe_bridge_and_nwc_peg.png)

![Accounting forensics](outputs/figures/stage1_forensics_dashboard.png)

![Valuation football field and Monte Carlo](outputs/figures/stage2_valuation_football_field_and_mc.png)

![LBO deleveraging and bridge](outputs/figures/stage2_lbo_deleveraging_and_bridge.png)

![Exit comparison and waterfall](outputs/figures/stage3_exit_comparison_and_waterfall.png)

## Deliverables

- [Live 7-tab Excel Deal Book](outputs/reports/deals_valuation_fdd_dealbook.xlsx)
- [Investment Committee PDF Memo](outputs/reports/deals_valuation_fdd_ic_memo.pdf)

## Peer Selection & Exclusions

The automated peer set is limited to domestic US GAAP issuers: Adient, Aptiv, Autoliv, BorgWarner, Dana, Visteon and Gentex. Magna International (MGA) is excluded because it reports as a Canadian FPI on Form 40-F. Continental AG is excluded because it reports European IFRS rather than US GAAP. This preserves accounting comparability for XBRL-based comps.

## Primary Data Provenance

The SEC loader resolves Lear CIK `0000842162` and uses the submissions, companyfacts and filing manifest APIs. Live data attempts preserve exact accession numbers, form types and filing dates. Exchange quotes use NASDAQ Consolidated Tape endpoints with transparent cache or SEC cover-page fallback provenance. FRED DGS10 and SOFR are fetched from the official FRED graph CSV endpoints.

| Ticker | CIK | Primary Filing Source |
|---|---|---|
| LEA | 0000842162 | SEC EDGAR companyfacts / submissions |
| ADNT | 0001725057 | SEC EDGAR companyfacts / submissions |
| APTV | 0001521332 | SEC EDGAR companyfacts / submissions |
| ALV | 0001034670 | SEC EDGAR companyfacts / submissions |
| BWA | 0000908255 | SEC EDGAR companyfacts / submissions |
| DAN | 0000026984 | SEC EDGAR companyfacts / submissions |
| VC | 0001111928 | SEC EDGAR companyfacts / submissions |
| GNTX | 0000579150 | SEC EDGAR companyfacts / submissions |

The data loader also uses the SEC filing manifest exported at [data/raw/sec_filing_manifest.csv](data/raw/sec_filing_manifest.csv).

## Reproducibility

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m jupyter nbconvert --to notebook --execute --inplace notebooks\01_lea_fdd_lbo_exit_walkthrough.ipynb
```

Use `main.py --refresh` to force live SEC, FRED and NASDAQ refresh attempts.

## Interactive App

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Repository Structure

```text
.
|-- app.py
|-- config.py
|-- main.py
|-- data/raw/
|-- notebooks/
|-- outputs/figures/
|-- outputs/reports/
|-- src/
|   |-- sec_edgar.py
|   |-- market_data.py
|   |-- stage1_fdd.py
|   |-- stage2_valuation.py
|   |-- stage2_lbo.py
|   |-- stage3_exit.py
|   |-- plotting.py
|   |-- reporting_excel.py
|   `-- reporting_pdf.py
|-- tests/
`-- requirements.txt
```
