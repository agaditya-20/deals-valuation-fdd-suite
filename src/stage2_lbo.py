"""Six-year cash-flow LBO, debt schedule and sponsor equity value creation."""
from __future__ import annotations

import pandas as pd


def npv_irr(cashflows: list[float]) -> tuple[float, float]:
    import numpy_financial as npf
    irr = float(npf.irr(cashflows))
    moic = sum(max(value, 0) for value in cashflows[1:]) / (-cashflows[0])
    return irr, moic


def _fred_sofr(fred: pd.DataFrame, fallback: float) -> float:
    if fred.empty:
        return fallback
    values = fred
    if "Series" in values.columns:
        values = values.loc[values["Series"].astype(str).str.upper().eq("SOFR")]
    if "SOFR" not in values.columns:
        return fallback
    numeric = pd.to_numeric(values["SOFR"], errors="coerce").dropna()
    if numeric.empty:
        return fallback
    value = float(numeric.iloc[-1])
    return value / 100 if abs(value) > 1 else value


def _run_lbo_core(stage1: dict, valuation: dict, entry_multiple: float,
                  leverage_turns: float, exit_multiple: float, sofr: float,
                  advisory_fee_rate: float, financing_fee_rate: float,
                  tax_rate: float, rcf_commitment_rate: float,
                  rcf_spread: float, tla_spread: float, tlb_spread: float,
                  mezz_cash_rate: float, mezz_pik_rate: float,
                  tla_amortization: float, tlb_amortization: float) -> dict:
    qoe = float(stage1["qoe_ebitda"])
    enterprise_value = qoe * entry_multiple
    nwc_true_up = float(stage1["purchase_true_up"])
    advisory_fee = advisory_fee_rate * enterprise_value
    debt_initial = qoe * leverage_turns
    financing_fee = financing_fee_rate * debt_initial
    total_uses = enterprise_value + nwc_true_up + advisory_fee + financing_fee
    rcf_capacity = qoe * rcf_commitment_rate
    tla_initial = debt_initial * 0.28
    tlb_initial = debt_initial * 0.52
    mezz_initial = debt_initial * 0.20
    tla, tlb, mezz, rcf = tla_initial, tlb_initial, mezz_initial, 0.0
    cash = 0.0
    base = valuation["cases"]["Base"].reset_index(drop=True)
    if len(base) < 5:
        raise ValueError("LBO requires at least five forecast years.")
    schedule = []
    for row in base.itertuples(index=False):
        year = int(row.Year)
        ebitda = float(row.EBITDA)
        ebit = float(getattr(row, "EBIT", ebitda - float(getattr(row, "DA", 0.0))))
        capex = float(row.Capex)
        delta_nwc = float(getattr(row, "DeltaNWC", 0.0))
        rcf_interest = rcf * (sofr + rcf_spread)
        tla_interest = tla * (sofr + tla_spread)
        tlb_interest = tlb * (sofr + tlb_spread)
        mezz_cash_interest = mezz * mezz_cash_rate
        mezz_pik_interest = mezz * mezz_pik_rate
        cash_interest = rcf_interest + tla_interest + tlb_interest + mezz_cash_interest
        total_interest = cash_interest + mezz_pik_interest
        rcf_commitment_fee = max(rcf_capacity - rcf, 0.0) * 0.005
        cash_taxes = max(ebit - cash_interest - rcf_commitment_fee, 0.0) * tax_rate
        cfads = ebitda - cash_taxes - capex - delta_nwc - cash_interest - rcf_commitment_fee

        mandatory_tla = min(tla, tla_initial * tla_amortization)
        mandatory_tlb = min(tlb, tlb_initial * tlb_amortization)
        tla -= mandatory_tla
        tlb -= mandatory_tlb
        mezz += mezz_pik_interest

        cash_after_mandatory = cash + cfads - mandatory_tla - mandatory_tlb
        rcf_draw = 0.0
        rcf_repayment = 0.0
        tlb_repayment = 0.0
        tla_repayment = 0.0
        shortfall = 0.0
        if cash_after_mandatory < 0:
            rcf_draw = min(-cash_after_mandatory, max(rcf_capacity - rcf, 0.0))
            rcf += rcf_draw
            cash_after_mandatory += rcf_draw
            shortfall = max(-cash_after_mandatory, 0.0)
            cash = max(cash_after_mandatory, 0.0)
        else:
            excess_cash = cash_after_mandatory
            rcf_repayment = min(rcf, excess_cash)
            rcf -= rcf_repayment
            excess_cash -= rcf_repayment
            tlb_repayment = min(tlb, excess_cash)
            tlb -= tlb_repayment
            excess_cash -= tlb_repayment
            tla_repayment = min(tla, excess_cash)
            tla -= tla_repayment
            excess_cash -= tla_repayment
            cash = excess_cash

        debt = rcf + tla + tlb + mezz
        net_debt = debt - cash
        schedule.append({
            "Year": year, "EBITDA": ebitda, "EBIT": ebit, "CFADS": cfads,
            "CashTaxes": cash_taxes, "RCF": rcf, "TLA": tla, "TLB": tlb, "Mezz": mezz,
            "Interest": total_interest, "CashInterest": cash_interest,
            "RCFCommitmentFee": rcf_commitment_fee,
            "PIKInterest": mezz_pik_interest, "CashFlow": cfads,
            "Cash": cash, "NetDebt": net_debt, "RCFDraw": rcf_draw,
            "RCFRepayment": rcf_repayment, "MandatoryPrincipal": mandatory_tla + mandatory_tlb,
            "OptionalTLBRepayment": tlb_repayment, "OptionalTLARepayment": tla_repayment,
            "UnfundedShortfall": shortfall,
        })
    schedule_frame = pd.DataFrame(schedule)
    exit_row = schedule_frame.loc[schedule_frame["Year"] == 5]
    if exit_row.empty:
        raise ValueError("LBO forecast is missing year five.")
    year5 = exit_row.iloc[0]
    exit_ebitda = float(year5["EBITDA"])
    exit_enterprise_value = exit_ebitda * exit_multiple
    exit_net_debt = float(year5["NetDebt"])
    exit_equity = max(exit_enterprise_value - exit_net_debt, 0.0)
    sponsor_entry = total_uses - debt_initial
    if sponsor_entry <= 0:
        raise ValueError("Entry sponsor equity must be positive.")
    gross_moic = exit_equity / sponsor_entry
    gross_irr = gross_moic ** (1 / 5) - 1

    ebitda_growth = (exit_ebitda - qoe) * entry_multiple
    multiple_expansion = exit_ebitda * (exit_multiple - entry_multiple)
    deleveraging = debt_initial - exit_net_debt
    nwc_credit = -nwc_true_up
    fee_contribution = -(advisory_fee + financing_fee)
    bridge_difference = (
        ebitda_growth + multiple_expansion + deleveraging + nwc_credit
        + fee_contribution - (exit_equity - sponsor_entry)
    )
    return {
        "enterprise_value": enterprise_value, "debt_initial": debt_initial,
        "sponsor_entry": sponsor_entry, "total_uses": total_uses,
        "entry_net_debt": debt_initial, "advisory_fee": advisory_fee,
        "financing_fee": financing_fee, "advisory_fee_rate": advisory_fee_rate,
        "financing_fee_rate": financing_fee_rate, "tax_rate": tax_rate,
        "nwc_true_up": nwc_true_up, "entry_multiple": entry_multiple,
        "leverage_turns": leverage_turns, "exit_multiple": exit_multiple, "sofr": sofr,
        "rcf_capacity": rcf_capacity, "rcf_commitment_rate": rcf_commitment_rate,
        "schedule": schedule_frame, "exit_ebitda": exit_ebitda,
        "exit_enterprise_value": exit_enterprise_value, "exit_net_debt": exit_net_debt,
        "exit_equity": exit_equity, "gross_irr": gross_irr,
        "gross_moic": gross_moic,
        "bridge": {
            "EBITDA Growth": ebitda_growth, "Multiple Expansion": multiple_expansion,
            "Deleveraging & Cash": deleveraging, "NWC True-Up Credit": nwc_credit,
            "Transaction Fees": fee_contribution, "Exit Sponsor Equity": exit_equity,
            "Entry Sponsor Equity": sponsor_entry, "Difference": bridge_difference,
        },
    }


def run_lbo(stage1: dict, valuation: dict, entry_multiple: float = 6.5,
            leverage_turns: float = 4.75, exit_multiple: float = 6.5,
            sofr: float = 0.0365, fred: pd.DataFrame | None = None,
            advisory_fee_rate: float = 0.015, financing_fee_rate: float = 0.025,
            tax_rate: float = 0.24, rcf_commitment_rate: float = 0.25,
            rcf_spread: float = 0.025, tla_spread: float = 0.0275,
            tlb_spread: float = 0.0375, mezz_cash_rate: float = 0.10,
            mezz_pik_rate: float = 0.0, tla_amortization: float = 0.05,
            tlb_amortization: float = 0.01,
            _include_sensitivities: bool = True) -> dict:
    if fred is not None:
        sofr = _fred_sofr(fred, sofr)
    inputs = {
        "advisory_fee_rate": advisory_fee_rate, "financing_fee_rate": financing_fee_rate,
        "tax_rate": tax_rate, "rcf_commitment_rate": rcf_commitment_rate,
        "rcf_spread": rcf_spread, "tla_spread": tla_spread, "tlb_spread": tlb_spread,
        "mezz_cash_rate": mezz_cash_rate, "mezz_pik_rate": mezz_pik_rate,
        "tla_amortization": tla_amortization, "tlb_amortization": tlb_amortization,
    }
    result = _run_lbo_core(
        stage1, valuation, entry_multiple, leverage_turns, exit_multiple, sofr, **inputs
    )
    if not _include_sensitivities:
        return result

    entry_axis = [5.5, 6.0, 6.5, 7.0, 7.5]
    exit_axis = [5.0, 5.5, 6.0, 6.5, 7.0, 7.5, 8.0]
    leverage_axis = [4.0, 4.5, 4.75, 5.0, 5.5, 6.0]

    entry_exit_irr = pd.DataFrame(index=entry_axis, columns=exit_axis, dtype=float)
    for entry_case in entry_axis:
        for exit_case in exit_axis:
            scenario = _run_lbo_core(
                stage1, valuation, entry_case, leverage_turns, exit_case, sofr, **inputs
            )
            entry_exit_irr.loc[entry_case, exit_case] = scenario["gross_irr"]

    leverage_exit_irr = pd.DataFrame(index=leverage_axis, columns=exit_axis, dtype=float)
    leverage_exit_moic = pd.DataFrame(index=leverage_axis, columns=exit_axis, dtype=float)
    for leverage_case in leverage_axis:
        for exit_case in exit_axis:
            scenario = _run_lbo_core(
                stage1, valuation, entry_multiple, leverage_case, exit_case, sofr, **inputs
            )
            leverage_exit_irr.loc[leverage_case, exit_case] = scenario["gross_irr"]
            leverage_exit_moic.loc[leverage_case, exit_case] = scenario["gross_moic"]
    result["sensitivity_matrices"] = {
        "Entry Multiple x Exit Multiple - IRR": entry_exit_irr,
        "Leverage x Exit Multiple - IRR": leverage_exit_irr,
        "Leverage x Exit Multiple - MOIC": leverage_exit_moic,
    }
    return result
