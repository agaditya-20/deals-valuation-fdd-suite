"""Institutional formula-driven 7-tab Excel Deal Book."""
from __future__ import annotations

from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.comments import Comment
from openpyxl.utils import get_column_letter
import pandas as pd

from config import DATA_RAW_DIR, REPORTS_DIR

NAVY = "12324A"
BLUE = "0000FF"
GREEN = "008000"
WHITE = "FFFFFF"
LIGHT = "EAF0F3"
XBRL_TAGS = {
    "Revenue": "Revenues",
    "EBIT": "OperatingIncomeLoss",
    "DA": "DepreciationDepletionAndAmortization",
    "NetIncome": "NetIncomeLoss",
    "Cash": "CashAndCashEquivalentsAtCarryingValue",
    "LongTermDebt": "LongTermDebtNoncurrent",
    "ShortTermDebt": "DebtCurrent",
    "LeaseLiability": "OperatingLeaseLiability",
    "PensionLiability": "DefinedBenefitPlanAccumulatedBenefitObligation",
    "DilutedShares": "WeightedAverageNumberOfDilutedSharesOutstanding",
}


def _header(ws, title: str) -> None:
    ws.merge_cells("A1:H1")
    ws["A1"] = title
    ws["A1"].fill = PatternFill("solid", fgColor=NAVY)
    ws["A1"].font = Font(name="Arial", color=WHITE, bold=True, size=12)
    ws.freeze_panes = "A4"


def _section(ws, cell: str, title: str) -> None:
    ws[cell] = title
    ws[cell].fill = PatternFill("solid", fgColor=NAVY)
    ws[cell].font = Font(name="Arial", color=WHITE, bold=True)


def _provenance_comment(row: pd.Series, tag: str) -> Comment:
    cik = str(row.get("CIK", "")).split(".")[0].zfill(10)
    accession = str(row.get("Accession_Number", ""))
    filed = str(row.get("Filing_Date", ""))
    form = str(row.get("Form_Type", ""))
    return Comment(
        f"SEC EDGAR {form}; CIK {cik}; Accession Number {accession}; "
        f"Filing Date {filed}; XBRL tag {tag}.",
        "SEC EDGAR",
    )


def _tag_for_column(column: str) -> str:
    if column == "EBITDA":
        return "OperatingIncomeLoss + DepreciationDepletionAndAmortization"
    if column == "TotalDebt":
        return "ShortTermBorrowings + LongTermDebtNoncurrent + OperatingLeaseLiability"
    return XBRL_TAGS.get(column, column)


def _formula(cell, formula: str, number_format: str | None = None) -> None:
    cell.value = formula
    cell.font = Font(name="Arial", color=GREEN)
    if number_format:
        cell.number_format = number_format


def build_excel(stage1, valuation, lbo, stage3, annual, quarterly, peers) -> str:
    wb = Workbook()
    wb.remove(wb.active)
    names = [
        "Deal_Control_&_Exec_Summary",
        "SEC_Primary_Financials_&_Peers",
        "Stage1_QoE_NWC_&_Forensics",
        "Stage2_3Statement_&_DCF",
        "Stage2_Comps_&_PE_LBO",
        "Stage3_Exit_Recap_&_Waterfall",
        "Source_Directory",
    ]
    for name in names:
        _header(wb.create_sheet(name), "Deals, Valuation & FDD Suite — Lear Corporation")

    control = wb[names[0]]
    assumptions = [
        ("WACC", valuation["wacc"], "0.0%"),
        ("Terminal Growth", valuation["terminal_growth"], "0.0%"),
        ("Entry Multiple", lbo["entry_multiple"], '0.0"x"'),
        ("Exit Multiple", lbo["exit_multiple"], '0.0"x"'),
        ("Leverage Turns", lbo["leverage_turns"], '0.00"x"'),
        ("SOFR", lbo["sofr"], "0.00%"),
        ("Strategic Premium", 1.0, '0.0"x"'),
        ("IPO Discount", 0.10, "0.0%"),
        ("Carry", 0.20, "0.0%"),
        ("Preferred Return", 0.08, "0.0%"),
        ("IPO Spread", 0.06, "0.0%"),
        ("Restructuring Credit", stage1["restructuring_credit"], "0.0%"),
        ("Include Impairments", int(stage1["qoe_adjustments"]["Asset / Goodwill Impairments"] > 0), "0"),
        ("Include SBC", int(stage1["sbc_addback_enabled"]), "0"),
        ("Standalone Addback ($M)", stage1["qoe_adjustments"]["Run-Rate Standalone"], "$#,##0.0"),
        ("NWC Peg Method", stage1["nwc_peg_method"], "@"),
        ("NWC Collar Enabled", int(stage1["nwc_collar"] is not None), "0"),
        ("NWC Collar ($M)", stage1["nwc_collar"] or 0.0, "$#,##0.0"),
        ("Forecast Revenue Growth", 0.035, "0.0%"),
        ("Forecast EBITDA Margin", valuation["cases"]["Base"]["EBITDA"].iloc[0]
         / valuation["cases"]["Base"]["Revenue"].iloc[0], "0.0%"),
        ("Tax Rate", stage1["effective_tax_rate"], "0.0%"),
        ("Capex / Revenue", 0.032, "0.0%"),
        ("DSO (days)", stage1["dso"], "0.0"),
        ("DIO (days)", stage1["dio"], "0.0"),
        ("DPO (days)", stage1["dpo"], "0.0"),
        ("D&A / Revenue",
         (stage1["reported_ebitda"] - stage1["reported_ebit"])
         / float(peers.loc[peers["Ticker"] == "LEA", "Revenue"].iloc[0]),
         "0.0%"),
        ("Opening Debt ($M)", float(peers.loc[peers["Ticker"] == "LEA", "TotalDebt"].iloc[0]),
         "$#,##0.0"),
        ("Dividend Recap Enabled", int(stage3["recap"]["Enabled"]), "0"),
        ("Management MIP", 0.08, "0.0%"),
        ("Management Rollover", 0.05, "0.0%"),
        ("Risk-free Rate", valuation["rf"], "0.00%"),
        ("Unlevered Beta", valuation["unlevered_beta"], "0.00x"),
        ("Equity Risk Premium", valuation["equity_risk_premium"], "0.00%"),
        ("Target Market Cap ($M)", float(peers.loc[peers["Ticker"] == "LEA", "MarketCap"].iloc[0]),
         "$#,##0.0"),
        ("LBO Cash Tax Rate", 0.24, "0.0%"),
    ]
    for row_number, (label, value, number_format) in enumerate(assumptions, 4):
        control.cell(row_number, 1, label)
        input_cell = control.cell(row_number, 2, value)
        input_cell.font = Font(name="Arial", color=BLUE)
        input_cell.number_format = number_format
        input_cell.comment = Comment(f"Editable {label} control input.", "agaditya-20")
    _section(control, "A40", "3-Stage Executive Summary")
    executive_summary = [
        ("QoE-Adjusted EBITDA ($M)", "='Stage1_QoE_NWC_&_Forensics'!C16", "$#,##0.0"),
        ("DCF PGM Implied Share Price", "='Stage2_3Statement_&_DCF'!C53", "$0.00"),
        ("DCF Exit-Multiple Implied Share Price", "='Stage2_3Statement_&_DCF'!C56", "$0.00"),
        ("Year-5 Base LBO Gross IRR", "='Stage2_Comps_&_PE_LBO'!C35", "0.0%"),
        ("Year-5 Base LBO Gross MOIC", "='Stage2_Comps_&_PE_LBO'!C36", "0.00x"),
        ("Recommended Exit", "='Stage3_Exit_Recap_&_Waterfall'!A6", "@"),
    ]
    for row_number, (label, formula, number_format) in enumerate(executive_summary, 41):
        control.cell(row_number, 1, label)
        _formula(control.cell(row_number, 3), formula, number_format)

    sec_ws = wb[names[1]]
    _section(sec_ws, "A4", "A. Lear 6-Year Annual SEC Financials ($M, except shares)")
    manifest_path = DATA_RAW_DIR / "sec_filing_manifest.csv"
    manifest = pd.read_csv(manifest_path, dtype={"CIK": str}) if manifest_path.exists() else pd.DataFrame()
    lea_filings = manifest.loc[manifest["Ticker"] == "LEA"] if not manifest.empty else pd.DataFrame()
    for column, heading in enumerate(annual.columns, 1):
        sec_ws.cell(5, column, heading)
    annual_records = annual.to_dict("records")
    annual_row_by_year = {}
    for row_number, record in enumerate(annual_records, 6):
        annual_row_by_year[int(record["Fiscal_Year"])] = row_number
        matching_filing = lea_filings.loc[
            (lea_filings["Form_Type"] == "10-K")
            & (lea_filings["Fiscal_Period_End"].astype(str) == str(record["Fiscal_Period_End"]))
        ] if not lea_filings.empty else pd.DataFrame()
        if matching_filing.empty and not lea_filings.empty:
            matching_filing = lea_filings.loc[lea_filings["Form_Type"] == "10-K"].tail(1)
        for column, heading in enumerate(annual.columns, 1):
            cell = sec_ws.cell(row_number, column, record[heading])
            if heading in ("EBIT", "DA", "Revenue", "LongTermDebt", "ShortTermDebt",
                           "LeaseLiability", "PensionLiability", "Cash", "DilutedShares"):
                if not matching_filing.empty:
                    cell.comment = _provenance_comment(matching_filing.iloc[-1], XBRL_TAGS.get(heading, heading))

    _section(sec_ws, "A13", "B. 8-Quarter Standalone Revenue & Operating NWC ($M)")
    quarter_headers = ["Quarter", "Revenue", "AR", "Inventory", "Prepaids", "AP",
                       "AccruedLiabilities", "OperatingNWC"]
    quarter_column_by_name = {
        heading: get_column_letter(column)
        for column, heading in enumerate(quarter_headers, 1)
    }
    for column, heading in enumerate(quarter_headers, 1):
        sec_ws.cell(15, column, heading)
    for row_number, record in enumerate(quarterly.to_dict("records"), 16):
        sec_ws.cell(row_number, 1, record["Quarter"])
        sec_ws.cell(row_number, 2, record["Revenue"])
        for column, heading in enumerate(quarter_headers[2:7], 3):
            sec_ws.cell(row_number, column, record.get(heading, 0) or 0)
        _formula(sec_ws.cell(row_number, 8),
                 f"=C{row_number}+D{row_number}+E{row_number}-F{row_number}-G{row_number}",
                 "$#,##0.0")
        filing = lea_filings.loc[lea_filings["Fiscal_Period_End"].astype(str) == str(record["Quarter"])] if not lea_filings.empty else pd.DataFrame()
        if filing.empty and not lea_filings.empty:
            filing = lea_filings.loc[lea_filings["Form_Type"] == "10-K"].tail(1)
        if not filing.empty:
            citation = filing.iloc[-1]
            sec_ws.cell(row_number, 2).comment = _provenance_comment(citation, XBRL_TAGS["Revenue"])

    _section(sec_ws, "A26", "C. 8-Company SEC LTM Trading Comps")
    peer_headers = ["Ticker", "Revenue", "EBITDA", "EBIT", "NetIncome", "Cash", "TotalDebt",
                    "DilutedShares", "ExchangePrice", "MarketCap", "EnterpriseValue",
                    "EV/EBITDA", "EV/EBIT", "EV/Revenue", "P/E"]
    for column, heading in enumerate(peer_headers, 1):
        sec_ws.cell(28, column, heading)
    peer_filings = manifest.sort_values("Filing_Date") if not manifest.empty else pd.DataFrame()
    for row_number, record in enumerate(peers.to_dict("records"), 29):
        ticker = str(record["Ticker"])
        sec_ws.cell(row_number, 1, ticker)
        for column, heading in enumerate(peer_headers[1:8], 2):
            sec_ws.cell(row_number, column, record.get(heading, record.get("LeaseLiabilities", 0)))
        price = record.get("MarketPrice", record.get("ExchangePrice", 0))
        sec_ws.cell(row_number, 9, price)
        _formula(sec_ws.cell(row_number, 10), f"=I{row_number}*H{row_number}", "$#,##0.0")
        _formula(sec_ws.cell(row_number, 11), f"=J{row_number}+G{row_number}-F{row_number}", "$#,##0.0")
        _formula(sec_ws.cell(row_number, 12), f'=IF(C{row_number}=0,0,K{row_number}/C{row_number})', '0.00"x"')
        _formula(sec_ws.cell(row_number, 13), f'=IF(D{row_number}=0,0,K{row_number}/D{row_number})', '0.00"x"')
        _formula(sec_ws.cell(row_number, 14), f'=IF(B{row_number}=0,0,K{row_number}/B{row_number})', '0.00"x"')
        _formula(sec_ws.cell(row_number, 15), f'=IF(E{row_number}<=0,"N/M",J{row_number}/E{row_number})', '0.00"x"')
        filing = peer_filings.loc[peer_filings["Ticker"] == ticker] if not peer_filings.empty else pd.DataFrame()
        filing = filing.loc[filing["Form_Type"] == "10-K"].tail(1) if not filing.empty else filing
        if not filing.empty:
            citation = filing.iloc[-1]
            for column, heading in enumerate(peer_headers[1:9], 2):
                tag = _tag_for_column(heading)
                if heading == "ExchangePrice":
                    provenance = str(record.get("Provenance", "NASDAQ Consolidated Tape"))
                    sec_ws.cell(row_number, column).comment = Comment(
                        f"NASDAQ Consolidated Tape quote for {ticker}; provenance: {provenance}.",
                        "NASDAQ",
                    )
                elif heading in ("Revenue", "EBITDA", "EBIT", "NetIncome", "Cash", "TotalDebt", "DilutedShares"):
                    sec_ws.cell(row_number, column).comment = _provenance_comment(citation, tag)

    summary_headers = ["Peer Metric", "25th", "Median", "Mean", "75th"]
    for column, heading in enumerate(summary_headers, 16):
        sec_ws.cell(38, column, heading)
    peer_statistics = [("EV/EBITDA", "L"), ("EV/EBIT", "M"),
                       ("EV/Revenue", "N"), ("P/E", "O")]
    for row_number, (label, column) in enumerate(peer_statistics, 39):
        sec_ws.cell(row_number, 16, label)
        _formula(sec_ws.cell(row_number, 17), f"=PERCENTILE.INC({column}30:{column}36,0.25)", '0.00"x"')
        _formula(sec_ws.cell(row_number, 18), f"=MEDIAN({column}30:{column}36)", '0.00"x"')
        _formula(sec_ws.cell(row_number, 19), f"=AVERAGE({column}30:{column}36)", '0.00"x"')
        _formula(sec_ws.cell(row_number, 20), f"=PERCENTILE.INC({column}30:{column}36,0.75)", '0.00"x"')

    stage1_ws = wb[names[2]]
    _section(stage1_ws, "A4", "Reported to QoE-Adjusted EBITDA ($M)")
    stage1_ws.append(["Item", "Adjustment ($M)", "Live Value / Running Subtotal"])
    column_by_name = {
        heading: get_column_letter(column) for column, heading in enumerate(annual.columns, 1)
    }

    def sec_annual_ref(heading: str, row_number: int = 11) -> str:
        return f"'SEC_Primary_Financials_&_Peers'!{column_by_name[heading]}{row_number}"

    def sec_quarter_ref(heading: str, row_number: int) -> str:
        return (
            f"'SEC_Primary_Financials_&_Peers'!"
            f"{quarter_column_by_name[heading]}{row_number}"
        )

    _formula(stage1_ws["C6"],
             f"={sec_annual_ref('EBIT')}+{sec_annual_ref('DA')}",
             "$#,##0.0")
    stage1_ws["A6"] = "Reported EBITDA"
    for row_number, (label, value) in enumerate(stage1["qoe_adjustments"].items(), 7):
        stage1_ws.cell(row_number, 1, label)
        if label == "Restructuring Credit":
            adjustment_formula = (
                f"=MAX('SEC_Primary_Financials_&_Peers'!{column_by_name['Restructuring']}11,0)"
                " *'Deal_Control_&_Exec_Summary'!$B$15"
            )
        elif label == "Asset / Goodwill Impairments":
            impairment_columns = [
                column_by_name[name] for name in
                ("ImpairmentHeldForUse", "ImpairmentDisposed", "OtherAssetImpairment")
                if name in column_by_name
            ]
            impairment_refs = "+".join(
                f"MAX('SEC_Primary_Financials_&_Peers'!{column}11,0)"
                for column in impairment_columns
            ) or f"MAX('SEC_Primary_Financials_&_Peers'!{column_by_name.get('Impairment', 'A')}11,0)"
            adjustment_formula = f"=({impairment_refs})*'Deal_Control_&_Exec_Summary'!$B$16"
        elif label == "Share-Based Compensation" and "SBC" in column_by_name:
            adjustment_formula = (
                f"=MAX('SEC_Primary_Financials_&_Peers'!{column_by_name['SBC']}11,0)"
                " *'Deal_Control_&_Exec_Summary'!$B$17"
            )
        elif label == "Run-Rate Standalone":
            adjustment_formula = "='Deal_Control_&_Exec_Summary'!$B$18"
        else:
            adjustment_formula = "=0"
        _formula(stage1_ws.cell(row_number, 2), adjustment_formula, "$#,##0.0")
        _formula(stage1_ws.cell(row_number, 3), f"=C{row_number-1}+B{row_number}", "$#,##0.0")
    stage1_ws["A13"] = "LTM Operating NWC Peg"
    nwc_column = quarter_column_by_name["OperatingNWC"]
    quarter_column = quarter_column_by_name["Quarter"]
    _formula(
        stage1_ws["C13"],
        f'=IF(\'Deal_Control_&_Exec_Summary\'!$B$19="mean",'
        f"AVERAGE('SEC_Primary_Financials_&_Peers'!{nwc_column}20:{nwc_column}23),"
        f'IF(\'Deal_Control_&_Exec_Summary\'!$B$19="median",'
        f"MEDIAN('SEC_Primary_Financials_&_Peers'!{nwc_column}20:{nwc_column}23),"
        f'IF(\'Deal_Control_&_Exec_Summary\'!$B$19="latest",'
        f"{sec_quarter_ref('OperatingNWC', 23)},"
        f'AVERAGEIF(\'SEC_Primary_Financials_&_Peers\'!{quarter_column}16:{quarter_column}23,'
        f'"*"&RIGHT({sec_quarter_ref("Quarter", 23)},1),'
        f'\'SEC_Primary_Financials_&_Peers\'!{nwc_column}16:{nwc_column}23))))',
        "$#,##0.0",
    )
    stage1_ws["A14"] = "Purchase Price True-Up"
    _formula(
        stage1_ws["C14"],
        '=IF(\'Deal_Control_&_Exec_Summary\'!$B$20=1,'
        'MAX(-\'Deal_Control_&_Exec_Summary\'!$B$21,'
        'MIN(\'Deal_Control_&_Exec_Summary\'!$B$21,'
        f'{sec_quarter_ref("OperatingNWC", 23)}-C13)),'
        f'{sec_quarter_ref("OperatingNWC", 23)}-C13)',
        "$#,##0.0;-$#,##0.0",
    )
    stage1_ws["A15"] = "FDD Adjusted Net Debt"
    debt_refs = [
        f"'SEC_Primary_Financials_&_Peers'!{column_by_name['LongTermDebt']}11",
        f"'SEC_Primary_Financials_&_Peers'!{column_by_name['ShortTermDebt']}11",
        f"'SEC_Primary_Financials_&_Peers'!{column_by_name['LeaseLiability']}11",
        f"'SEC_Primary_Financials_&_Peers'!{column_by_name['PensionLiability']}11",
        f"0.02*'SEC_Primary_Financials_&_Peers'!{column_by_name['Revenue']}11",
        f"'SEC_Primary_Financials_&_Peers'!{column_by_name['Cash']}11",
    ]
    _formula(stage1_ws["C15"], "=" + "+".join(debt_refs[:5]) + "-" + debt_refs[5], "$#,##0.0")
    stage1_ws["A16"] = "QoE-Adjusted EBITDA"
    _formula(stage1_ws["C16"], f"=C{6+len(stage1['qoe_adjustments'])}", "$#,##0.0")

    _section(stage1_ws, "A19", "Accounting Forensics — SEC-Derived Trend")
    forensic_headers = ["Fiscal Year", "Altman Z", "Beneish M", "Piotroski F"]
    for column, heading in enumerate(forensic_headers, 1):
        stage1_ws.cell(20, column, heading)
    for row_number, year in enumerate(stage1["altman_z"].index, 21):
        stage1_ws.cell(row_number, 1, int(year))
        stage1_ws.cell(row_number, 2, float(stage1["altman_z"].loc[year]))
        stage1_ws.cell(row_number, 3, (
            float(stage1["beneish_m"].loc[year])
            if year in stage1["beneish_m"].index else None
        ))
        stage1_ws.cell(row_number, 4, (
            int(stage1["piotroski_f"].loc[year])
            if year in stage1["piotroski_f"].index else None
        ))
    stage1_ws["A28"] = "Latest Sloan Accrual Ratio"
    stage1_ws["B28"] = float(stage1["sloan_accrual"])
    stage1_ws["B28"].number_format = "0.0%"

    dcf_ws = wb[names[3]]
    _section(dcf_ws, "A4", "Base 3-Statement Forecast and DCF ($M, except per share)")
    forecast_headers = [
        "Year", "Revenue", "EBITDA", "NOPAT", "Capex", "UFCF", "Assets", "Liabilities",
        "Equity", "BS_Check", "PV of UFCF", "DA", "EBIT", "Interest", "CashTaxes",
        "NetIncome", "AR", "Inventory", "AP", "OtherOperatingLiabilities", "NWC",
        "DeltaNWC", "CFO", "CFI", "CFF", "DebtRepayment", "Cash", "Debt", "PP&E",
    ]
    for column, heading in enumerate(forecast_headers, 1):
        dcf_ws.cell(5, column, heading)
    base_revenue_ref = sec_annual_ref("Revenue")
    opening_equity = (
        f"({sec_quarter_ref('OperatingNWC', 23)}+{base_revenue_ref}*30%"
        f"-'Deal_Control_&_Exec_Summary'!$B$30-MAX({base_revenue_ref}*14%-"
        f"{base_revenue_ref}*'Deal_Control_&_Exec_Summary'!$B$28/365-"
        f"{sec_annual_ref('AccruedLiabilities')},0))"
    )
    for row_number in range(6, 12):
        year = row_number - 5
        previous_row = row_number - 1
        dcf_ws.cell(row_number, 1, year)
        _formula(dcf_ws.cell(row_number, 2),
                 f"={base_revenue_ref}*(1+'Deal_Control_&_Exec_Summary'!$B$22)^A{row_number}",
                 "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 3),
                 f"=B{row_number}*('Deal_Control_&_Exec_Summary'!$B$23"
                 f"+0.2%*(A{row_number}-1))", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 12),
                 f"=B{row_number}*'Deal_Control_&_Exec_Summary'!$B$29", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 13), f"=C{row_number}-L{row_number}", "$#,##0.0")
        previous_debt = (
            "'Deal_Control_&_Exec_Summary'!$B$30" if row_number == 6 else f"AB{previous_row}"
        )
        _formula(
            dcf_ws.cell(row_number, 14),
            f"={previous_debt}*('Deal_Control_&_Exec_Summary'!$B$9+3.25%)",
            "$#,##0.0",
        )
        _formula(dcf_ws.cell(row_number, 15),
                 f"=MAX(M{row_number}-N{row_number},0)*'Deal_Control_&_Exec_Summary'!$B$24",
                 "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 4),
                 f"=M{row_number}-MAX(M{row_number},0)*'Deal_Control_&_Exec_Summary'!$B$24",
                 "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 5),
                 f"=B{row_number}*'Deal_Control_&_Exec_Summary'!$B$25", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 17),
                 f"=B{row_number}*'Deal_Control_&_Exec_Summary'!$B$26/365", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 18),
                 f"=B{row_number}*'Deal_Control_&_Exec_Summary'!$B$27/365", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 19),
                 f"=B{row_number}*'Deal_Control_&_Exec_Summary'!$B$28/365", "$#,##0.0")
        _formula(
            dcf_ws.cell(row_number, 20),
            f"=MAX({base_revenue_ref}*14%-{base_revenue_ref}*"
            f"'Deal_Control_&_Exec_Summary'!$B$28/365-"
            f"{sec_annual_ref('AccruedLiabilities')},0)",
            "$#,##0.0",
        )
        _formula(dcf_ws.cell(row_number, 21),
                 f"=Q{row_number}+R{row_number}+B{row_number}*"
                 f"{sec_annual_ref('Prepaids')}/{base_revenue_ref}-S{row_number}-"
                 f"B{row_number}*{sec_annual_ref('AccruedLiabilities')}/{base_revenue_ref}",
                 "$#,##0.0")
        prior_nwc = (
            sec_quarter_ref("OperatingNWC", 23)
            if row_number == 6 else f"U{previous_row}"
        )
        _formula(dcf_ws.cell(row_number, 22), f"=U{row_number}-{prior_nwc}", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 16),
                 f"=M{row_number}-N{row_number}-O{row_number}", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 23),
                 f"=P{row_number}+L{row_number}-V{row_number}", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 24), f"=-E{row_number}", "$#,##0.0")
        prior_ppe = (
            f"{base_revenue_ref}*30%" if row_number == 6 else f"AC{previous_row}"
        )
        _formula(dcf_ws.cell(row_number, 26),
                 f"=MIN({previous_debt},250,MAX(W{row_number}+X{row_number},0))",
                 "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 25), f"=-Z{row_number}", "$#,##0.0")
        prior_cash = "0" if row_number == 6 else f"AA{previous_row}"
        _formula(dcf_ws.cell(row_number, 27),
                 f"={prior_cash}+W{row_number}+X{row_number}+Y{row_number}", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 28),
                 f"={previous_debt}-Z{row_number}", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 29),
                 f"={prior_ppe}+E{row_number}-L{row_number}", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 7),
                 f"=AA{row_number}+Q{row_number}+R{row_number}+B{row_number}*"
                 f"{sec_annual_ref('Prepaids')}/{base_revenue_ref}+AC{row_number}",
                 "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 8),
                 f"=AB{row_number}+S{row_number}+B{row_number}*"
                 f"{sec_annual_ref('AccruedLiabilities')}/{base_revenue_ref}+T{row_number}",
                 "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 9),
                 f"={opening_equity}+SUM(P$6:P{row_number})", "$#,##0.0")
        _formula(dcf_ws.cell(row_number, 10),
                 f"=G{row_number}-(H{row_number}+I{row_number})", "$#,##0.00")
        _formula(dcf_ws.cell(row_number, 6),
                 f"=D{row_number}+L{row_number}-E{row_number}-V{row_number}", "$#,##0.0")
        discount_row = row_number + 35
        _formula(dcf_ws.cell(row_number, 11),
                 f"=F{row_number}*C{discount_row}", "$#,##0.0")

    for row_number, label, formula, number_format in [
        (38, "WACC", "='Deal_Control_&_Exec_Summary'!B4", "0.00%"),
        (39, "Terminal Growth", "='Deal_Control_&_Exec_Summary'!B5", "0.00%"),
        (40, "Exit Multiple", "='Deal_Control_&_Exec_Summary'!B7", '0.00"x"'),
    ]:
        dcf_ws.cell(row_number, 1, label)
        _formula(dcf_ws.cell(row_number, 3), formula, number_format)
    for row_number in range(41, 47):
        year = row_number - 40
        dcf_ws.cell(row_number, 1, f"Year {year} Discount Factor")
        _formula(dcf_ws.cell(row_number, 3), f"=1/(1+$C$38)^{year}", "0.0000x")
    outputs = [
        (47, "PGM Terminal Value", "=F10*(1+$C$39)/($C$38-$C$39)", "$#,##0.0"),
        (48, "Exit-Multiple Terminal Value", "=C40*C10", "$#,##0.0"),
        (49, "FDD Adjusted Net Debt", "='Stage1_QoE_NWC_&_Forensics'!C15", "$#,##0.0"),
        (50, "Diluted Shares", f"={sec_annual_ref('DilutedShares')}", "#,##0.000"),
        (51, "PGM Enterprise Value", "=SUM(K6:K10)+C47*C45", "$#,##0.0"),
        (52, "PGM Equity Value", "=C51-C49", "$#,##0.0"),
        (53, "PGM Implied Share Price", "=C52/C50", "$0.00"),
        (54, "Exit-Multiple Enterprise Value", "=SUM(K6:K10)+C48*C45", "$#,##0.0"),
        (55, "Exit-Multiple Equity Value", "=C54-C49", "$#,##0.0"),
        (56, "Exit-Multiple Implied Share Price", "=C55/C50", "$0.00"),
        (57, "20% IRR Target Entry Sponsor Equity", "='Stage2_Comps_&_PE_LBO'!C18/(1+20%)^5", "$#,##0.0"),
        (58, "LBO Ability-to-Pay Entry Enterprise Value",
         "=(C57+'Stage2_Comps_&_PE_LBO'!C9-'Stage2_Comps_&_PE_LBO'!C13-'Stage2_Comps_&_PE_LBO'!C12)/(1+1.5%)",
         "$#,##0.0"),
        (59, "LBO Ability-to-Pay Entry Multiple", "=C58/'Stage1_QoE_NWC_&_Forensics'!C16", '0.00"x"'),
        (60, "LBO Ability-to-Pay (20% IRR) Implied Share Price", "=(C58-C49)/C50", "$0.00"),
    ]
    for row_number, label, formula, number_format in outputs:
        dcf_ws.cell(row_number, 1, label)
        _formula(dcf_ws.cell(row_number, 3), formula, number_format)

    _section(dcf_ws, "E38", "Live WACC Build")
    wacc_rows = [
        (39, "Risk-free Rate", "='Deal_Control_&_Exec_Summary'!B34", "0.00%"),
        (40, "Unlevered Beta", "='Deal_Control_&_Exec_Summary'!B35", "0.00x"),
        (41, "Debt / Equity", "='Deal_Control_&_Exec_Summary'!B30/'Deal_Control_&_Exec_Summary'!B37", "0.00x"),
        (42, "Levered Beta", "=F40*(1+(1-'Deal_Control_&_Exec_Summary'!B24)*F41)", "0.00x"),
        (43, "Equity Risk Premium", "='Deal_Control_&_Exec_Summary'!B36", "0.00%"),
        (44, "Cost of Equity", "=F39+F42*F43", "0.00%"),
        (45, "Cost of Debt", "='Deal_Control_&_Exec_Summary'!B34+1.25%", "0.00%"),
        (46, "Equity Weight", "='Deal_Control_&_Exec_Summary'!B37/('Deal_Control_&_Exec_Summary'!B37+'Deal_Control_&_Exec_Summary'!B30)", "0.00%"),
        (47, "Debt Weight", "='Deal_Control_&_Exec_Summary'!B30/('Deal_Control_&_Exec_Summary'!B37+'Deal_Control_&_Exec_Summary'!B30)", "0.00%"),
        (48, "Calculated WACC", "=F44*F46+F45*(1-'Deal_Control_&_Exec_Summary'!B24)*F47", "0.00%"),
        (49, "Selected DCF WACC", "=C38", "0.00%"),
    ]
    for row_number, label, formula, number_format in wacc_rows:
        dcf_ws.cell(row_number, 5, label)
        _formula(dcf_ws.cell(row_number, 6), formula, number_format)

    lbo_ws = wb[names[4]]
    _section(lbo_ws, "A4", "Sources & Uses and 6-Year Debt Paydown ($M)")
    source_uses = [
        (5, "Total Uses", "=C8+C11+C12+C13", "$#,##0.0"),
        (6, "QoE-Adjusted EBITDA", "='Stage1_QoE_NWC_&_Forensics'!C16", "$#,##0.0"),
        (7, "Entry Multiple", "='Deal_Control_&_Exec_Summary'!B6", '0.00"x"'),
        (8, "Entry Enterprise Value", "=C6*C7", "$#,##0.0"),
        (9, "Initial Debt", "=C6*'Deal_Control_&_Exec_Summary'!B8", "$#,##0.0"),
        (10, "Entry Net Debt", "=C9", "$#,##0.0"),
        (11, "Advisory Fee", "=1.5%*C8", "$#,##0.0"),
        (12, "Financing Fee", "=2.5%*C9", "$#,##0.0"),
        (13, "NWC True-Up", "='Stage1_QoE_NWC_&_Forensics'!C14", "$#,##0.0;-$#,##0.0"),
        (14, "Entry Sponsor Equity", "=C5-C9", "$#,##0.0"),
        (15, "Exit Multiple", "='Deal_Control_&_Exec_Summary'!B7", '0.00"x"'),
        (16, "Year-5 Exit Enterprise Value", "=B25*C15", "$#,##0.0"),
        (17, "Year-5 Exit Net Debt", "=T25", "$#,##0.0"),
        (18, "Year-5 Exit Sponsor Equity", "=C16-C17", "$#,##0.0"),
    ]
    for row_number, label, formula, number_format in source_uses:
        lbo_ws.cell(row_number, 1, label)
        _formula(lbo_ws.cell(row_number, 3), formula, number_format)

    debt_headers = ["Year", "EBITDA", "Capex", "Beg RCF", "Beg TLA", "Beg TLB", "Beg Mezz",
                    "Cash Interest", "Cash Flow", "Mandatory TLA", "Mandatory TLB", "Excess Cash",
                    "RCF Repayment", "TLB Sweep", "End RCF", "End TLA", "End TLB",
                    "End Mezz", "Cash Accrued", "Net Debt", "Delta NWC", "Cash Taxes",
                    "CFADS", "PIK Interest", "RCF Draw", "TLA Sweep", "RCF Commitment Fee"]
    _section(lbo_ws, "A19", "Year-by-Year Debt Schedule")
    for column, heading in enumerate(debt_headers, 1):
        lbo_ws.cell(20, column, heading)
    for index in range(6):
        row_number = 21 + index
        forecast_row = 6 + index
        lbo_ws.cell(row_number, 1, index + 1)
        _formula(lbo_ws.cell(row_number, 2), f"='Stage2_3Statement_&_DCF'!C{forecast_row}", "$#,##0.0")
        _formula(lbo_ws.cell(row_number, 3), f"='Stage2_3Statement_&_DCF'!E{forecast_row}", "$#,##0.0")
        lbo_ws.cell(row_number, 4, "=0" if index == 0 else f"=O{row_number-1}")
        lbo_ws.cell(row_number, 5, "=$C$9*28%" if index == 0 else f"=P{row_number-1}")
        lbo_ws.cell(row_number, 6, "=$C$9*52%" if index == 0 else f"=Q{row_number-1}")
        lbo_ws.cell(row_number, 7, "=$C$9*20%" if index == 0 else f"=R{row_number-1}")
        _formula(lbo_ws.cell(row_number, 8),
                 f"=D{row_number}*('Deal_Control_&_Exec_Summary'!$B$9+2.5%)"
                 f"+E{row_number}*('Deal_Control_&_Exec_Summary'!$B$9+2.75%)"
                 f"+F{row_number}*('Deal_Control_&_Exec_Summary'!$B$9+3.75%)+G{row_number}*10%",
                 "$#,##0.0")
        _formula(lbo_ws.cell(row_number, 21),
                 f"='Stage2_3Statement_&_DCF'!V{forecast_row}", "$#,##0.0")
        _formula(lbo_ws.cell(row_number, 24), f"=G{row_number}*0%", "$#,##0.0")
        _formula(
            lbo_ws.cell(row_number, 27),
            f"=MAX($C$6*25%-D{row_number},0)*0.5%",
            "$#,##0.0",
        )
        _formula(lbo_ws.cell(row_number, 22),
                 f"=MAX('Stage2_3Statement_&_DCF'!M{forecast_row}-H{row_number}-AA{row_number},0)"
                 "*'Deal_Control_&_Exec_Summary'!$B$38", "$#,##0.0")
        _formula(lbo_ws.cell(row_number, 23),
                 f"=B{row_number}-V{row_number}-C{row_number}-U{row_number}"
                 f"-H{row_number}-AA{row_number}", "$#,##0.0")
        _formula(lbo_ws.cell(row_number, 9), f"=W{row_number}", "$#,##0.0")
        lbo_ws.cell(row_number, 10, f"=MIN(E{row_number},$C$9*28%*5%)")
        lbo_ws.cell(row_number, 11, f"=MIN(F{row_number},$C$9*52%*1%)")
        prior_cash = "0" if index == 0 else f"S{row_number-1}"
        lbo_ws.cell(
            row_number, 25,
            f"=MIN(MAX(J{row_number}+K{row_number}-{prior_cash}-I{row_number},0),"
            f"MAX($C$6*25%-D{row_number},0))",
        )
        lbo_ws.cell(
            row_number, 12,
            f"=MAX({prior_cash}+I{row_number}-J{row_number}-K{row_number},0)",
        )
        lbo_ws.cell(row_number, 13, f"=MIN(D{row_number},L{row_number})")
        lbo_ws.cell(row_number, 14, f"=MIN(MAX(F{row_number}-K{row_number},0),MAX(L{row_number}-M{row_number},0))")
        lbo_ws.cell(
            row_number, 26,
            f"=MIN(MAX(E{row_number}-J{row_number},0),MAX(L{row_number}-M{row_number}-N{row_number},0))",
        )
        lbo_ws.cell(row_number, 15, f"=MAX(D{row_number}-M{row_number}+Y{row_number},0)")
        lbo_ws.cell(row_number, 16, f"=MAX(E{row_number}-J{row_number}-Z{row_number},0)")
        lbo_ws.cell(row_number, 17, f"=MAX(F{row_number}-K{row_number}-N{row_number},0)")
        lbo_ws.cell(row_number, 18, f"=G{row_number}+X{row_number}")
        lbo_ws.cell(
            row_number, 19,
            f"=MAX({prior_cash}+I{row_number}-J{row_number}-K{row_number}"
            f"-M{row_number}-N{row_number}-Z{row_number}+Y{row_number},0)",
        )
        lbo_ws.cell(row_number, 20, f"=SUM(O{row_number}:R{row_number})-S{row_number}")

    _section(lbo_ws, "A28", "Five-Pillar Equity Value Creation Bridge")
    bridge_rows = [
        (29, "EBITDA Growth", "=(B25-C6)*C7"),
        (30, "Multiple Expansion", "=B25*(C15-C7)"),
        (31, "Deleveraging & Cash", "=C10-T25"),
        (32, "NWC True-Up Credit", "=-C13"),
        (33, "Transaction Fees", "=-(C11+C12)"),
        (34, "Bridge Check", "=SUM(C29:C33)-(C18-C14)"),
        (35, "Year-5 Base LBO Gross IRR", "=POWER(C36,1/5)-1"),
        (36, "Year-5 Base LBO Gross MOIC", "=C18/C14"),
    ]
    for row_number, label, formula in bridge_rows:
        lbo_ws.cell(row_number, 1, label)
        _formula(lbo_ws.cell(row_number, 3), formula, "0.00%" if row_number == 35 else "$#,##0.0")
    lbo_ws["C35"].number_format = "0.0%"
    lbo_ws["C36"].number_format = "0.00x"

    entry_exit = lbo["sensitivity_matrices"]["Entry Multiple x Exit Multiple - IRR"]
    _section(lbo_ws, "A39", "Live Gross IRR Sensitivity — Entry × Exit Multiple")
    lbo_ws.cell(40, 1, "Entry \\ Exit")
    for column, exit_case in enumerate(entry_exit.columns, 2):
        lbo_ws.cell(40, column, float(exit_case)).number_format = '0.00"x"'
    for row_number, entry_case in enumerate(entry_exit.index, 41):
        lbo_ws.cell(row_number, 1, float(entry_case)).number_format = '0.00"x"'
        for column in range(2, 2 + len(entry_exit.columns)):
            exit_equity = f"MAX($B$25*{get_column_letter(column)}$40-$T$25,0)"
            sponsor_equity = (
                f"MAX($C$6*$A{row_number}+$C$13+1.5%*$C$6*$A{row_number}"
                "+$C$12-$C$9,0.01)"
            )
            _formula(
                lbo_ws.cell(row_number, column),
                f"=POWER({exit_equity}/{sponsor_equity},1/5)-1",
                "0.0%",
            )
    leverage_exit = lbo["sensitivity_matrices"]["Leverage x Exit Multiple - IRR"]
    _section(lbo_ws, "A48", "Model Gross IRR Sensitivity — Leverage × Exit Multiple")
    lbo_ws.cell(49, 1, "Leverage \\ Exit")
    for column, exit_case in enumerate(leverage_exit.columns, 2):
        lbo_ws.cell(49, column, float(exit_case)).number_format = '0.00"x"'
    for row_number, leverage_case in enumerate(leverage_exit.index, 50):
        lbo_ws.cell(row_number, 1, float(leverage_case)).number_format = '0.00"x"'
        for column, exit_case in enumerate(leverage_exit.columns, 2):
            lbo_ws.cell(row_number, column, float(leverage_exit.loc[leverage_case, exit_case]))
            lbo_ws.cell(row_number, column).number_format = "0.0%"

    exit_ws = wb[names[5]]
    _section(exit_ws, "A4", "3-Path Exit, Timing, Recap & LP/GP/MIP Waterfall")
    for column, heading in enumerate(["Path", "Gross IRR", "Net LP IRR", "MOIC", "Exit EV", "Net Exit Equity"], 1):
        exit_ws.cell(5, column, heading)
    scenario_formulas = [
        ("Strategic Trade Sale", "='Stage2_Comps_&_PE_LBO'!B25*('Stage2_Comps_&_PE_LBO'!C15+'Deal_Control_&_Exec_Summary'!B10)",
         "=E6*98.5%-'Stage2_Comps_&_PE_LBO'!T25"),
        ("Secondary Buyout", "='Stage2_Comps_&_PE_LBO'!B25*'Stage2_Comps_&_PE_LBO'!C15",
         "=E7*98.5%-'Stage2_Comps_&_PE_LBO'!T25"),
        ("Dual-Track IPO", "='Stage2_Comps_&_PE_LBO'!B25*'Stage2_Comps_&_PE_LBO'!C15*(1-'Deal_Control_&_Exec_Summary'!B11)",
         "=(E8*(1-'Deal_Control_&_Exec_Summary'!B14)-'Stage2_Comps_&_PE_LBO'!T25)*97%"),
    ]
    entry_date = date.fromisoformat(str(stage3["entry_date"]))
    date_start = f"DATE({entry_date.year},{entry_date.month},{entry_date.day})"

    def excel_exit_date(hold_year: int) -> str:
        return f"DATE({entry_date.year + hold_year},{entry_date.month},{entry_date.day})"

    for row_number, (label, exit_ev_formula, equity_formula) in enumerate(scenario_formulas, 6):
        exit_ws.cell(row_number, 1, label)
        _formula(exit_ws.cell(row_number, 5), exit_ev_formula, "$#,##0.0")
        _formula(exit_ws.cell(row_number, 6), equity_formula, "$#,##0.0")
        exit_date_formula = excel_exit_date(5)
        _formula(
            exit_ws.cell(row_number, 2),
            f"=IFERROR(XIRR(CHOOSE({{1,2}},-'Stage2_Comps_&_PE_LBO'!C14,F{row_number}),"
            f"CHOOSE({{1,2}},{date_start},{exit_date_formula})),0)",
            "0.0%",
        )
        _formula(exit_ws.cell(row_number, 4), f"=F{row_number}/'Stage2_Comps_&_PE_LBO'!C14", "0.00x")

    helper_headers = [
        "LP Capital", "Management Rollover Capital", "Management MIP", "After MIP",
        "Capital Paid", "LP Return of Capital", "Management Return of Capital",
        "Preferred Paid", "LP Preferred", "Management Preferred", "Carry Base",
        "GP Catch-Up", "Residual", "LP Residual", "GP Carry", "Management Residual",
        "LP Distributions", "GP Distributions", "Management Distributions", "Check",
    ]
    for column, heading in enumerate(helper_headers, 7):
        exit_ws.cell(5, column, heading)

    def write_waterfall_helper(row_number: int, total_ref: str, hold_year: int = 5) -> None:
        formulas = [
            f"='Stage2_Comps_&_PE_LBO'!C14*(1-'Deal_Control_&_Exec_Summary'!B33)",
            f"='Stage2_Comps_&_PE_LBO'!C14*'Deal_Control_&_Exec_Summary'!B33",
            f"=MIN(MAX({total_ref}-'Stage2_Comps_&_PE_LBO'!C14,0)*'Deal_Control_&_Exec_Summary'!B32,{total_ref})",
            f"=MAX({total_ref}-I{row_number},0)",
            f"=MIN(J{row_number},G{row_number}+H{row_number})",
            f"=K{row_number}*(1-'Deal_Control_&_Exec_Summary'!B33)",
            f"=K{row_number}*'Deal_Control_&_Exec_Summary'!B33",
            f"=MIN(MAX(J{row_number}-K{row_number},0),(G{row_number}+H{row_number})*((1+'Deal_Control_&_Exec_Summary'!B13)^{hold_year}-1))",
            f"=N{row_number}*(1-'Deal_Control_&_Exec_Summary'!B33)",
            f"=N{row_number}*'Deal_Control_&_Exec_Summary'!B33",
            f"=MAX(J{row_number}-K{row_number}-N{row_number},0)",
            f"=MIN(Q{row_number},IF('Deal_Control_&_Exec_Summary'!B12<1,O{row_number}*'Deal_Control_&_Exec_Summary'!B12/(1-'Deal_Control_&_Exec_Summary'!B12),0))",
            f"=MAX(Q{row_number}-R{row_number},0)",
            f"=S{row_number}*(1-'Deal_Control_&_Exec_Summary'!B12)*(1-'Deal_Control_&_Exec_Summary'!B33)",
            f"=R{row_number}+S{row_number}*'Deal_Control_&_Exec_Summary'!B12",
            f"=S{row_number}*(1-'Deal_Control_&_Exec_Summary'!B12)*'Deal_Control_&_Exec_Summary'!B33",
            f"=L{row_number}+O{row_number}+T{row_number}",
            f"=U{row_number}",
            f"=M{row_number}+P{row_number}+V{row_number}+I{row_number}",
            f"={total_ref}-W{row_number}-X{row_number}-Y{row_number}",
        ]
        for column, formula in enumerate(formulas, 7):
            _formula(exit_ws.cell(row_number, column), formula, "$#,##0.0")

    for row_number in range(6, 9):
        exit_ws.cell(row_number, 7, None)
        write_waterfall_helper(row_number, f"F{row_number}")
        exit_date_formula = excel_exit_date(5)
        net_irr_formula = (
            f"=IFERROR(XIRR(CHOOSE({{1,2}},-G{row_number},W{row_number}),"
            f"CHOOSE({{1,2}},{date_start},{exit_date_formula})),0)"
        )
        if row_number == 8:
            gross_irr_formula = (
                f"=IFERROR(XIRR(CHOOSE({{1,2,3,4}},-'Stage2_Comps_&_PE_LBO'!C14,"
                f"F8*40%,F8*30%,F8*30%),"
                f"CHOOSE({{1,2,3,4}},{date_start},{exit_date_formula},"
                f"{exit_date_formula}+180,{exit_date_formula}+365)),0)"
            )
            _formula(exit_ws.cell(row_number, 2), gross_irr_formula, "0.0%")
            net_irr_formula = (
                f"=IFERROR(XIRR(CHOOSE({{1,2,3,4}},-G8,W8*40%,W8*30%,W8*30%),"
                f"CHOOSE({{1,2,3,4}},{date_start},{exit_date_formula},"
                f"{exit_date_formula}+180,{exit_date_formula}+365)),0)"
            )
        _formula(exit_ws.cell(row_number, 3), net_irr_formula, "0.0%")

    _section(exit_ws, "A12", "Y3-Y6 Optimal Exit Timing")
    for column, heading in enumerate(["Hold Year", "Gross IRR", "Net LP IRR", "MOIC", "Exit Equity"], 1):
        exit_ws.cell(13, column, heading)
    for row_number, hold_year in enumerate((3, 4, 5, 6), 14):
        schedule_row = 20 + hold_year
        exit_ws.cell(row_number, 1, hold_year)
        _formula(exit_ws.cell(row_number, 5),
                 f"='Stage2_Comps_&_PE_LBO'!B{schedule_row}*'Stage2_Comps_&_PE_LBO'!C15*98.5%-'Stage2_Comps_&_PE_LBO'!T{schedule_row}",
                 "$#,##0.0")
        _formula(
            exit_ws.cell(row_number, 2),
            f"=IFERROR(XIRR(CHOOSE({{1,2}},-'Stage2_Comps_&_PE_LBO'!C14,E{row_number}),"
            f"CHOOSE({{1,2}},{date_start},DATE({entry_date.year}+A{row_number},"
            f"{entry_date.month},{entry_date.day}))),0)",
            "0.0%",
        )
        _formula(exit_ws.cell(row_number, 4), f"=E{row_number}/'Stage2_Comps_&_PE_LBO'!C14", "0.00x")
        write_waterfall_helper(row_number, f"E{row_number}", hold_year)
        _formula(
            exit_ws.cell(row_number, 3),
            f"=IFERROR(XIRR(CHOOSE({{1,2}},-G{row_number},W{row_number}),"
            f"CHOOSE({{1,2}},{date_start},DATE({entry_date.year}+A{row_number},"
            f"{entry_date.month},{entry_date.day}))),0)",
            "0.0%",
        )

    _section(exit_ws, "A20", "Year 3 Dividend Recap")
    recap_rows = [
        (21, "Year 3 EBITDA", "='Stage2_Comps_&_PE_LBO'!B23", "$#,##0.0"),
        (22, "Year 3 Interest", "='Stage2_Comps_&_PE_LBO'!H23+'Stage2_Comps_&_PE_LBO'!X23", "$#,##0.0"),
        (23, "Year 3 Net Debt", "='Stage2_Comps_&_PE_LBO'!T23", "$#,##0.0"),
        (24, "Interest Coverage", "=C21/C22", "0.00x"),
        (25, "Recap Debt Capacity", "=C21*4.5", "$#,##0.0"),
        (26, "Year 3 Dividend Recap",
         "=IF(AND('Deal_Control_&_Exec_Summary'!B31=1,C24>=2.25),MAX(C25-C23,0),0)",
         "$#,##0.0"),
        (27, "Year-5 Post-Recap Net Debt",
         "='Stage2_Comps_&_PE_LBO'!T25+C26+C26*('Deal_Control_&_Exec_Summary'!B9+3.75%)*2",
         "$#,##0.0"),
        (28, "Year-5 Post-Recap Strategic Exit Equity",
         "=MAX('Stage2_Comps_&_PE_LBO'!B25*('Stage2_Comps_&_PE_LBO'!C15+'Deal_Control_&_Exec_Summary'!B10)*98.5%-C27,0)",
         "$#,##0.0"),
    ]
    for row_number, label, formula, number_format in recap_rows:
        exit_ws.cell(row_number, 1, label)
        _formula(exit_ws.cell(row_number, 3), formula, number_format)

    _section(exit_ws, "A29", "True European LP/GP/MIP Waterfall ($M)")
    waterfall_rows = [
        (30, "Total Distributable Exit Equity", "=F6", "$#,##0.0"),
        (31, "LP Invested Capital", "=G6", "$#,##0.0"),
        (32, "Management Rollover Capital", "=H6", "$#,##0.0"),
        (33, "Management MIP", "=I6", "$#,##0.0"),
        (34, "Distributable After MIP", "=J6", "$#,##0.0"),
        (35, "LP Return of Capital", "=L6", "$#,##0.0"),
        (36, "LP Preferred Return", "=O6", "$#,##0.0"),
        (37, "Carry Base", "=Q6", "$#,##0.0"),
        (38, "GP Catch-Up", "=R6", "$#,##0.0"),
        (39, "Residual After Catch-Up", "=S6", "$#,##0.0"),
        (40, "LP Residual Share", "=T6", "$#,##0.0"),
        (41, "GP Carry", "=U6", "$#,##0.0"),
        (42, "LP Total Distributions", "=W6", "$#,##0.0"),
        (43, "GP Total Distributions", "=X6", "$#,##0.0"),
        (44, "Management Total Distributions", "=Y6", "$#,##0.0"),
        (45, "Conservation Check", "=C30-SUM(C42:C44)", "$#,##0.00"),
    ]
    for row_number, label, formula, number_format in waterfall_rows:
        exit_ws.cell(row_number, 1, label)
        _formula(exit_ws.cell(row_number, 3), formula, number_format)

    _section(exit_ws, "A48", "Secondary Buyout (SBO) Feasibility")
    sbo_rows = [
        (49, "Year-5 EBITDA", "='Stage2_Comps_&_PE_LBO'!B25", "$#,##0.0"),
        (50, "SBO Entry Multiple", "='Stage2_Comps_&_PE_LBO'!C15", '0.00"x"'),
        (51, "SBO Entry Enterprise Value", "=C49*C50", "$#,##0.0"),
        (52, "SBO Entry Debt", "=MIN(C49*5,C51*85%)", "$#,##0.0"),
        (53, "SBO Sponsor Equity", "=MAX(C51-C52,0)", "$#,##0.0"),
        (54, "Annual EBITDA Growth",
         "=POWER(C49/'Stage1_QoE_NWC_&_Forensics'!C16,1/5)-1", "0.0%"),
        (55, "Projected Year-5 EBITDA", "=C49*(1+C54)^5", "$#,##0.0"),
        (56, "SBO Exit Enterprise Value", "=C55*C50", "$#,##0.0"),
        (57, "SBO Exit Debt", "=C52*55%", "$#,##0.0"),
        (58, "SBO Exit Equity", "=MAX(C56-C57,0)", "$#,##0.0"),
        (59, "SBO Gross MOIC", "=IFERROR(C58/C53,0)", "0.00x"),
        (60, "SBO Gross IRR", "=POWER(C59,1/5)-1", "0.0%"),
        (61, "SBO Feasible", "=C60>=18%", "General"),
    ]
    for row_number, label, formula, number_format in sbo_rows:
        exit_ws.cell(row_number, 1, label)
        _formula(exit_ws.cell(row_number, 3), formula, number_format)

    source_ws = wb[names[6]]
    source_headers = ["Source / Ticker", "CIK / Series", "Form / Data", "Accession / Endpoint",
                      "Filing / Quote Date", "Fiscal Period End", "Key XBRL Tags / Provenance", "Workbook Block"]
    for column, heading in enumerate(source_headers, 1):
        source_ws.cell(3, column, heading)
    for row_number, record in enumerate(manifest.to_dict("records"), 4):
        source_ws.cell(row_number, 1, record["Ticker"])
        source_ws.cell(row_number, 2, str(record["CIK"]).zfill(10))
        source_ws.cell(row_number, 3, record["Form_Type"])
        source_ws.cell(row_number, 4, record["Accession_Number"])
        source_ws.cell(row_number, 5, record["Filing_Date"])
        source_ws.cell(row_number, 6, record["Fiscal_Period_End"])
        source_ws.cell(row_number, 7, record["Key_XBRL_Tags"])
        source_ws.cell(row_number, 8, "SEC_Primary_Financials_&_Peers")

    source_row = 4 + len(manifest)
    fred_path = DATA_RAW_DIR / "fred_rates.csv"
    if fred_path.exists():
        fred = pd.read_csv(fred_path)
        fred_latest_date = str(fred.iloc[-1, 0]) if not fred.empty else ""
        for series in ("DGS10", "SOFR"):
            source_ws.cell(source_row, 1, "FRED")
            source_ws.cell(source_row, 2, series)
            source_ws.cell(source_row, 3, "Daily rate series")
            source_ws.cell(source_row, 4, f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}")
            source_ws.cell(source_row, 5, fred_latest_date)
            source_ws.cell(source_row, 7, f"Federal Reserve Economic Data ({series})")
            source_ws.cell(source_row, 8, "Deal_Control_&_Exec_Summary")
            source_row += 1
    quote_path = DATA_RAW_DIR / "exchange_quotes_primary.csv"
    if quote_path.exists():
        quote_data = pd.read_csv(quote_path)
        for record in quote_data.to_dict("records"):
            source_ws.cell(source_row, 1, f"NASDAQ {record['Ticker']}")
            source_ws.cell(source_row, 2, "NASDAQ Consolidated Tape")
            source_ws.cell(source_row, 3, "Consolidated quote")
            source_ws.cell(source_row, 4, "https://api.nasdaq.com/api/quote")
            source_ws.cell(source_row, 5, record.get("QuoteTimestamp", ""))
            source_ws.cell(source_row, 7, str(record.get("Provenance", "NASDAQ Consolidated Tape")))
            source_ws.cell(source_row, 8, "SEC_Primary_Financials_&_Peers")
            source_row += 1
    spy_path = DATA_RAW_DIR / "spy_historical_closes_2y.csv"
    if spy_path.exists():
        spy = pd.read_csv(spy_path)
        source_ws.cell(source_row, 1, "SPY")
        source_ws.cell(source_row, 2, "0000884394")
        source_ws.cell(source_row, 3, "Benchmark ETF daily close history")
        source_ws.cell(source_row, 4, "data/raw/spy_historical_closes_2y.csv")
        source_ws.cell(source_row, 5, str(spy["Date"].max()) if not spy.empty else "")
        source_ws.cell(source_row, 7, f"SPY close history; {len(spy)} observations")
        source_ws.cell(source_row, 8, "Stage2 valuation / market beta")

    for ws in wb.worksheets:
        for column in range(1, ws.max_column + 1):
            ws.column_dimensions[get_column_letter(column)].width = min(36, max(12, ws.column_dimensions[get_column_letter(column)].width or 12))
        for row in ws.iter_rows():
            for cell in row:
                color = cell.font.color.rgb if cell.font.color and cell.font.color.type == "rgb" else "000000"
                if cell.row != 1 and cell.font.bold is False:
                    cell.font = Font(name="Arial", size=10, color=color)
                cell.alignment = Alignment(vertical="center")

    wb.calculation.fullCalcOnLoad = True
    wb.calculation.forceFullCalc = True
    wb.calculation.calcMode = "auto"
    path = REPORTS_DIR / "deals_valuation_fdd_dealbook.xlsx"
    wb.save(path)
    return str(path)
