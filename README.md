# Deals, Valuation & FDD Suite — Lear Corporation (NYSE: LEA)

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![SEC EDGAR](https://img.shields.io/badge/Primary-SEC%20EDGAR-12324A)](#primary-data-provenance)
[![Monte Carlo](https://img.shields.io/badge/Monte%20Carlo-5000%20Draws-A855F7)](#deal-headline)
[![Excel](https://img.shields.io/badge/OpenPyXL-7--Tab%20Deal%20Book-4F8A65)](#reproducibility)
[![Streamlit](https://img.shields.io/badge/Streamlit-Interactive%20Deal%20Room-FF4B4B)](#interactive-app)

## Executive Summary

An independent, reproducible buy-side FDD, intrinsic valuation and private-equity exit suite for Lear Corporation (NYSE: LEA). Version 2.2 links SEC-reported financials to editable QoE and NWC assumptions, accounting forensics, a balanced six-year 3-statement forecast and WACC build, dual-method DCF, Monte Carlo and sensitivity analysis, seven US GAAP peers, a CFADS-based four-tranche LBO, three exit paths, dividend recap/SBO feasibility and a true European LP/GP/management waterfall.

## Deal Headline

| KPI | Verified Output |
|---|---:|
| FY2025 SEC Revenue | $23,259.1M |
| QoE-Adjusted EBITDA | $1,567.0M |
| 8-Quarter LTM NWC Peg | $1,113.3M |
| FDD Adjusted Net Debt | $3,614.8M |
| DCF PGM Intrinsic Value | $183.63/share |
| DCF Exit-Multiple Intrinsic Value | $161.38/share |
| 7-Peer SEC EV/EBITDA Median | 7.28x |
| FDD-Net-Debt EV/EBITDA Comps | $96.43–$186.32/share (median $145.27) |
| Standard-Net-Debt EV/EBITDA Comps | $117.78–$207.66/share (median $166.62) |
| LBO Ability-to-Pay at 20% Gross IRR | $127.16/share (6.66x entry) |
| Dynamic WACC | 8.38% (5.02% Rf; 1.12x levered beta; 10.62% Ke; 6.27% Kd) |
| Year-1 Base UFCF | $633.2M |
| Year-1 Base Balance-Sheet Check | $0.00M |
| Year-5 Base LBO Gross IRR / Gross MOIC | 21.9% / 2.70x |
| Recommended Exit Path | Strategic Trade Sale |

The FDD net-debt bridge uses the SEC XBRL accumulated benefit obligation as the pension input. This yields $3,614.8M from the stated debt, lease, pension, trapped-cash and cash components.

Cash-free/debt-free entry uses include the negative NWC true-up and advisory/financing fees; initial debt is $7,443.0M and sponsor equity is $2,962.2M. The exact Year-5 equity bridge is EBITDA Growth +$3,707.2M, Multiple Expansion $0.0M, Deleveraging & Cash +$1,537.9M, NWC True-Up Credit +$118.8M, and Transaction Fees -$338.9M.

The European waterfall allocates capital, preferred return, GP catch-up, residual carry, management rollover and MIP from actual exit proceeds; the model checks full conservation. LP net IRR is calculated from those distributions and IPO lockup cash-flow dates, not a blanket haircut. The recalculated seven-tab workbook contains 716 formulas: Executive Summary 6, SEC Financials & Peers 72, Stage 1 15, Stage 2 DCF 202, Stage 2 LBO 213, Stage 3 Exit & Waterfall 208, and Source Directory 0.

The Streamlit deal room has a persistent four-expander sidebar control hub with a reset action. QoE, NWC method/collar, WACC, terminal assumptions, financing, exit, recap and waterfall assumptions update the live views. The football field marks LBO ability-to-pay with a diamond; the static deliverables add LBO sensitivity, NWC and forensics charts, with exit-date/recap context on the waterfall. Version 2.2 aligns the forecast with FY2025 Operating NWC (including Prepaids and Accrued Liabilities), eliminates the Year-1 BS check, syncs staggered IPO XIRRs between Excel and Python, and corrects dollar labels; it preserves the v2.1 recalculated debt schedule, circular-waterfall fix and interactive IPO-fee/exit controls.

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
| ADNT | 0001670541 | SEC EDGAR companyfacts / submissions |
| APTV | 0001521332 | SEC EDGAR companyfacts / submissions |
| ALV | 0001034670 | SEC EDGAR companyfacts / submissions |
| BWA | 0000908255 | SEC EDGAR companyfacts / submissions |
| DAN | 0000026780 | SEC EDGAR companyfacts / submissions |
| VC | 0001111335 | SEC EDGAR companyfacts / submissions |
| GNTX | 0000355811 | SEC EDGAR companyfacts / submissions |
| SPY | 0000884394 | Benchmark ETF daily close history (not an SEC peer) |

The data loader also uses the SEC filing manifest exported at [data/raw/sec_filing_manifest.csv](data/raw/sec_filing_manifest.csv).
The SPY benchmark history is stored at [data/raw/spy_historical_closes_2y.csv](data/raw/spy_historical_closes_2y.csv) and is used only for market-beta benchmarking.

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
