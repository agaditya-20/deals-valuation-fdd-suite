"""Exit paths, dividend recap, timing curve and European-style waterfall."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import TypeAlias


CashFlowDate: TypeAlias = date | datetime | str | float | int


def xirr(cashflows: list[tuple[float, CashFlowDate]]) -> float:
    """Solve annualized return using actual day counts for dated cash flows.

    Numeric second values remain supported as year fractions for compatibility
    with callers that already supply elapsed years.
    """
    if not cashflows:
        raise ValueError("XIRR requires at least one cash flow.")

    dated = isinstance(cashflows[0][1], (date, datetime, str))
    if any(isinstance(when, (date, datetime, str)) != dated for _, when in cashflows):
        raise TypeError("XIRR cash-flow dates must be either all dates or all year fractions.")

    if dated:
        date_values = [
            (
                when.date()
                if isinstance(when, datetime)
                else date.fromisoformat(when)
                if isinstance(when, str)
                else when
            )
            for _, when in cashflows
        ]
        start = min(date_values)
        periods = [
            (float(amount), (when - start).days / 365.0)
            for (amount, _), when in zip(cashflows, date_values)
        ]
    else:
        periods = [(float(amount), float(when)) for amount, when in cashflows]
        if any(years < 0 for _, years in periods):
            raise ValueError("XIRR year fractions cannot be negative.")

    nonzero = [amount for amount, _ in periods if amount != 0]
    if not any(amount < 0 for amount in nonzero) or not any(amount > 0 for amount in nonzero):
        raise ValueError("XIRR requires at least one negative and one positive cash flow.")
    if sum(amount < 0 for amount in nonzero) > 1:
        signs = [amount > 0 for amount, _ in periods if amount != 0]
        if any(left != right for left, right in zip(signs, signs[1:])):
            raise ValueError("XIRR is ambiguous when cash-flow signs change more than once.")

    def npv(rate: float) -> float:
        return sum(amount / (1.0 + rate) ** years for amount, years in periods)

    lower = -0.999999999
    upper = 1.0
    low_value = npv(lower)
    high_value = npv(upper)
    while low_value * high_value > 0 and upper < 1_000_000:
        upper = upper * 2.0 + 1.0
        high_value = npv(upper)
    if low_value * high_value > 0:
        raise ValueError("XIRR could not bracket a real return for these cash flows.")

    for _ in range(250):
        midpoint = (lower + upper) / 2.0
        mid_value = npv(midpoint)
        if abs(mid_value) <= 1e-10:
            return midpoint
        if low_value * mid_value <= 0:
            upper = midpoint
            high_value = mid_value
        else:
            lower = midpoint
            low_value = mid_value
        if upper - lower <= 1e-12 * max(1.0, abs(midpoint)):
            break
    return (lower + upper) / 2.0


def _anniversary(start: date, years: int) -> date:
    try:
        return start.replace(year=start.year + years)
    except ValueError:
        return start.replace(month=2, day=28, year=start.year + years)


def _as_date(value: date | datetime | str | None) -> date:
    if value is None:
        return date.today()
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _cashflow_rows(cashflows: list[tuple[float, date]]) -> list[dict]:
    return [
        {"Date": when.isoformat(), "Amount": float(amount)}
        for amount, when in cashflows
        if amount
    ]


def next_buyer_feasibility(
    year5_ebitda: float,
    entry_multiple: float = 5.0,
    annual_ebitda_growth: float = 0.04,
    exit_multiple: float | None = None,
    hold_years: int = 5,
) -> dict:
    """Test a five-year SBO at the sponsor's multiple and forecast growth."""
    if year5_ebitda <= 0:
        raise ValueError("Year-5 EBITDA must be positive for SBO feasibility.")
    if (
        entry_multiple <= 0
        or (exit_multiple is not None and exit_multiple <= 0)
        or annual_ebitda_growth <= -1
        or hold_years <= 0
    ):
        raise ValueError("SBO multiples, growth and hold period must be economically valid.")

    exit_multiple = entry_multiple if exit_multiple is None else exit_multiple
    entry_ev = year5_ebitda * entry_multiple
    entry_debt = min(year5_ebitda * 5.0, entry_ev * 0.85)
    sponsor_equity = max(entry_ev - entry_debt, 0.0)
    projected_ebitda = year5_ebitda * (1.0 + annual_ebitda_growth) ** hold_years
    exit_ev = projected_ebitda * exit_multiple
    exit_debt = entry_debt * 0.55
    exit_equity = max(exit_ev - exit_debt, 0.0)
    gross_moic = exit_equity / sponsor_equity if sponsor_equity else 0.0
    gross_irr = gross_moic ** (1.0 / hold_years) - 1.0 if gross_moic else -1.0
    return {
        "EntryEV": entry_ev,
        "EntryMultiple": entry_multiple,
        "ExitMultiple": exit_multiple,
        "EntryDebt": entry_debt,
        "Debt": entry_debt,
        "SponsorEquity": sponsor_equity,
        "ProjectedExitEBITDA": projected_ebitda,
        "AnnualEBITDAGrowth": annual_ebitda_growth,
        "HoldYears": hold_years,
        "ExitEV": exit_ev,
        "ExitDebt": exit_debt,
        "ExitEquity": exit_equity,
        "GrossMOIC": gross_moic,
        "GrossIRR": gross_irr,
        "Feasible": gross_irr >= 0.18,
    }


def _allocate_waterfall(
    gross_cashflows: list[tuple[float, date]],
    sponsor_entry: float,
    entry_date: date,
    carry: float,
    pref: float,
    mip_rate: float,
    rollover_share: float,
) -> dict:
    total_distributions = sum(amount for amount, _ in gross_cashflows)
    lp_capital = sponsor_entry * (1.0 - rollover_share)
    rollover_capital = sponsor_entry * rollover_share
    total_capital = lp_capital + rollover_capital
    end_date = max((when for _, when in gross_cashflows), default=entry_date)
    pref_years = max((end_date - entry_date).days / 365.0, 0.0)

    capital_paid = min(total_distributions, total_capital)
    profit_before_mip = max(total_distributions - total_capital, 0.0)
    mip = min(profit_before_mip * mip_rate, total_distributions)
    after_mip = max(total_distributions - mip, 0.0)
    capital_paid = min(after_mip, total_capital)
    lp_return_capital = capital_paid * (1.0 - rollover_share)
    rollover_return_capital = capital_paid * rollover_share

    remaining = max(after_mip - capital_paid, 0.0)
    lp_pref_due = lp_capital * ((1.0 + pref) ** pref_years - 1.0)
    rollover_pref_due = rollover_capital * ((1.0 + pref) ** pref_years - 1.0)
    total_pref_due = lp_pref_due + rollover_pref_due
    preferred_paid = min(remaining, total_pref_due)
    lp_preferred = (
        preferred_paid * (1.0 - rollover_share)
        if total_pref_due
        else 0.0
    )
    rollover_preferred = preferred_paid * rollover_share if total_pref_due else 0.0
    carry_base = max(remaining - preferred_paid, 0.0)
    catch_up_due = lp_preferred * carry / (1.0 - carry) if carry < 1.0 else 0.0
    gp_catch_up = min(carry_base, catch_up_due)
    residual = max(carry_base - gp_catch_up, 0.0)
    gp_carry = gp_catch_up + residual * carry
    lp_residual = residual * (1.0 - carry) * (1.0 - rollover_share)
    rollover_residual = residual * (1.0 - carry) * rollover_share

    lp_total = lp_return_capital + lp_preferred + lp_residual
    rollover_total = rollover_return_capital + rollover_preferred + rollover_residual
    management_total = rollover_total + mip
    total_allocated = lp_total + gp_carry + management_total
    difference = total_allocated - total_distributions

    lp_share = lp_total / total_distributions if total_distributions else 0.0
    gross_lp_share = 1.0 - rollover_share
    lp_flows = [(lp_capital * -1.0, entry_date)]
    gross_lp_flows = [(lp_capital * -1.0, entry_date)]
    lp_flows.extend((amount * lp_share, when) for amount, when in gross_cashflows if amount)
    gross_lp_flows.extend(
        (amount * gross_lp_share, when) for amount, when in gross_cashflows if amount
    )
    net_lp_distributions = sum(amount for amount, _ in lp_flows if amount > 0)
    gross_lp_distributions = sum(amount for amount, _ in gross_lp_flows if amount > 0)
    net_lp_irr = xirr(lp_flows) if net_lp_distributions else 0.0
    gross_lp_irr = xirr(gross_lp_flows) if gross_lp_distributions else 0.0
    net_lp_moic = net_lp_distributions / lp_capital if lp_capital else 0.0
    gross_lp_moic = gross_lp_distributions / lp_capital if lp_capital else 0.0

    return {
        "LP": lp_total,
        "GP_Carry": gp_carry,
        "Management_MIP": mip,
        "Management_Rollover": rollover_total,
        "Management_Rollover_and_MIP": management_total,
        "Total": total_allocated,
        "Difference": difference,
        "GrossLPIRR": gross_lp_irr,
        "NetLPIRR": net_lp_irr,
        "GrossLPMOIC": gross_lp_moic,
        "NetLPMOIC": net_lp_moic,
        "LP_Return_Capital": lp_return_capital,
        "LP_Preferred": lp_preferred,
        "LP_Residual": lp_residual,
        "GP_Catch_Up": gp_catch_up,
        "Carry_Rate": carry,
        "LP_Invested_Capital": lp_capital,
        "Management_Rollover_Invested_Capital": rollover_capital,
        "Distributable_After_Management": max(
            after_mip - rollover_return_capital - rollover_preferred, 0.0
        ),
        "Total_Distributable_Exit_Equity": total_distributions,
        "Pref_Accrual_Years": pref_years,
        "NetLPDistributions": net_lp_distributions,
        "GrossLPDistributions": gross_lp_distributions,
        "LP_CashFlows": _cashflow_rows(
            [(amount, when) for amount, when in lp_flows if amount]
        ),
        "CashFlows": _cashflow_rows(gross_cashflows),
    }


def _exit_cashflows(
    path: str,
    exit_equity: float,
    exit_date: date,
    ipo_lockup_schedule: tuple[tuple[float, int], ...],
) -> list[tuple[float, date]]:
    if path != "Dual-Track IPO":
        return [(exit_equity, exit_date)]
    return [
        (exit_equity * share, exit_date + timedelta(days=release_days))
        for share, release_days in ipo_lockup_schedule
    ]


def run_stage3(
    lbo: dict,
    strategic_premium: float = 1.0,
    ipo_discount: float = 0.10,
    carry: float = 0.20,
    pref: float = 0.08,
    recap_enabled: bool = False,
    ipo_spread: float = 0.06,
    *,
    mip_rate: float = 0.08,
    rollover_share: float = 0.05,
    entry_date: date | datetime | str | None = None,
) -> dict:
    schedule = lbo["schedule"]
    entry = _as_date(entry_date if entry_date is not None else lbo.get("entry_date"))
    sponsor_entry = float(lbo["sponsor_entry"])
    base_multiple = float(lbo.get("base_multiple", lbo["exit_multiple"]))
    year5 = schedule.loc[schedule["Year"] == 5].iloc[0]
    year5_ebitda = float(year5["EBITDA"])
    ipo_lockup_schedule = ((0.40, 0), (0.30, 180), (0.30, 365))

    if sponsor_entry <= 0:
        raise ValueError("Sponsor entry equity must be positive.")
    if not 0 <= carry < 1 or not 0 <= rollover_share < 1 or pref <= -1:
        raise ValueError("Carry, rollover and preferred-return assumptions are invalid.")
    if not 0 <= mip_rate <= 1 or not 0 <= ipo_discount < 1 or not 0 <= ipo_spread < 1:
        raise ValueError("MIP, IPO discount and IPO spread assumptions are invalid.")

    year1_ebitda = float(schedule.loc[schedule["Year"] == 1, "EBITDA"].iloc[0])
    entry_multiple = float(lbo.get("entry_multiple", base_multiple))
    entry_ebitda = lbo.get("entry_ebitda")
    if entry_ebitda is None and lbo.get("enterprise_value") is not None:
        entry_ebitda = float(lbo["enterprise_value"]) / entry_multiple
    growth_horizon = 5 if entry_ebitda is not None else 4
    growth_base_ebitda = float(entry_ebitda) if entry_ebitda is not None else year1_ebitda
    growth_cagr = (
        (year5_ebitda / growth_base_ebitda) ** (1.0 / growth_horizon) - 1.0
        if growth_base_ebitda > 0
        else 0.0
    )
    feasibility = next_buyer_feasibility(
        year5_ebitda,
        entry_multiple=base_multiple,
        annual_ebitda_growth=growth_cagr,
        exit_multiple=base_multiple,
        hold_years=5,
    )

    recap_proceeds = 0.0
    recap_coverage = 0.0
    recap_schedule: list[dict] = []
    year3 = schedule.loc[schedule["Year"] == 3].iloc[0]
    year3_interest = float(year3["Interest"])
    recap_coverage = float(year3["EBITDA"]) / max(year3_interest, 1.0)
    target_debt = float(year3["EBITDA"]) * 4.5
    if recap_enabled and recap_coverage >= 2.25:
        recap_proceeds = max(target_debt - float(year3["NetDebt"]), 0.0)

    if recap_proceeds > 0:
        sofr = float(lbo.get("sofr", 0.0365))
        incremental_rate = sofr + 0.0375
        cumulative_interest = 0.0
        for _, row in schedule.loc[schedule["Year"] >= 3].iterrows():
            year = int(row["Year"])
            incremental_interest = recap_proceeds * incremental_rate if year > 3 else 0.0
            cumulative_interest += incremental_interest
            base_net_debt = float(row["NetDebt"])
            post_recap_net_debt = base_net_debt + recap_proceeds + cumulative_interest
            recap_schedule.append({
                "Year": year,
                "EBITDA": float(row["EBITDA"]),
                "BaseNetDebt": base_net_debt,
                "RecapDebt": recap_proceeds,
                "IncrementalInterest": incremental_interest,
                "CumulativeIncrementalInterest": cumulative_interest,
                "PostRecapNetDebt": post_recap_net_debt,
                "BaseExitEquity": float(row["EBITDA"]) * base_multiple - base_net_debt,
                "PostRecapExitEquity": float(row["EBITDA"]) * base_multiple - post_recap_net_debt,
            })

    path_names = ("Strategic Trade Sale", "Secondary Buyout", "Dual-Track IPO")
    scenarios: dict[str, dict[int, dict]] = {name: {} for name in path_names}
    waterfalls: dict[str, dict[int, dict]] = {name: {} for name in path_names}
    recap_scenarios: dict[str, dict[int, dict]] = {name: {} for name in path_names}

    for hold in (3, 4, 5, 6):
        row = schedule.loc[schedule["Year"] == hold].iloc[0]
        ebitda = float(row["EBITDA"])
        net_debt = float(row["NetDebt"])
        exit_date = _anniversary(entry, hold)
        post_recap_row = next(
            (item for item in recap_schedule if item["Year"] == hold),
            None,
        )
        post_recap_net_debt = (
            float(post_recap_row["PostRecapNetDebt"])
            if post_recap_row is not None
            else net_debt
        )

        path_values = {
            "Strategic Trade Sale": (
                ebitda * (base_multiple + strategic_premium),
                max(ebitda * (base_multiple + strategic_premium) * 0.985 - net_debt, 0.0),
            ),
            "Secondary Buyout": (
                ebitda * base_multiple,
                max(ebitda * base_multiple * 0.985 - net_debt, 0.0),
            ),
            "Dual-Track IPO": (
                ebitda * base_multiple * (1.0 - ipo_discount),
                max(
                    (ebitda * base_multiple * (1.0 - ipo_discount) * (1.0 - ipo_spread)
                     - net_debt) * 0.97,
                    0.0,
                ),
            ),
        }
        post_recap_values = {
            "Strategic Trade Sale": (
                ebitda * (base_multiple + strategic_premium),
                max(
                    ebitda * (base_multiple + strategic_premium) * 0.985
                    - post_recap_net_debt,
                    0.0,
                ),
            ),
            "Secondary Buyout": (
                ebitda * base_multiple,
                max(ebitda * base_multiple * 0.985 - post_recap_net_debt, 0.0),
            ),
            "Dual-Track IPO": (
                ebitda * base_multiple * (1.0 - ipo_discount),
                max(
                    (ebitda * base_multiple * (1.0 - ipo_discount) * (1.0 - ipo_spread)
                     - post_recap_net_debt) * 0.97,
                    0.0,
                ),
            ),
        }

        for path in path_names:
            ev, exit_equity = path_values[path]
            gross_cashflows = _exit_cashflows(path, exit_equity, exit_date, ipo_lockup_schedule)
            waterfall = _allocate_waterfall(
                gross_cashflows, sponsor_entry, entry, carry, pref, mip_rate, rollover_share
            )
            gross_irr = (
                xirr([(-sponsor_entry, entry)] + gross_cashflows)
                if sum(amount for amount, _ in gross_cashflows) > 0
                else -1.0
            )
            scenarios[path][hold] = {
                "Path": path,
                "HoldYear": hold,
                "EV": ev,
                "NetExitEquity": exit_equity,
                "GrossIRR": gross_irr,
                "MOIC": sum(amount for amount, _ in gross_cashflows) / sponsor_entry,
                "NetLPIRR": waterfall["NetLPIRR"],
                "NetLPMOIC": waterfall["NetLPMOIC"],
                "NetLPDistributions": waterfall["NetLPDistributions"],
                "ExitDate": exit_date.isoformat(),
                "GrossCashFlows": _cashflow_rows(gross_cashflows),
                "Waterfall": waterfall,
            }
            waterfalls[path][hold] = waterfall

            if recap_proceeds > 0:
                recap_date = _anniversary(entry, 3)
                recap_cashflows = [(recap_proceeds, recap_date)] + _exit_cashflows(
                    path, post_recap_values[path][1], exit_date, ipo_lockup_schedule
                )
                recap_waterfall = _allocate_waterfall(
                    recap_cashflows,
                    sponsor_entry,
                    entry,
                    carry,
                    pref,
                    mip_rate,
                    rollover_share,
                )
                recap_scenarios[path][hold] = {
                    "Path": path,
                    "HoldYear": hold,
                    "EV": post_recap_values[path][0],
                    "NetExitEquity": post_recap_values[path][1],
                    "RecapDistribution": recap_proceeds,
                    "TotalGrossDistributions": sum(
                        amount for amount, _ in recap_cashflows
                    ),
                    "GrossIRR": xirr([(-sponsor_entry, entry)] + recap_cashflows),
                    "MOIC": sum(amount for amount, _ in recap_cashflows) / sponsor_entry,
                    "NetLPIRR": recap_waterfall["NetLPIRR"],
                    "NetLPMOIC": recap_waterfall["NetLPMOIC"],
                    "NetLPDistributions": recap_waterfall["NetLPDistributions"],
                    "ExitDate": exit_date.isoformat(),
                    "GrossCashFlows": _cashflow_rows(recap_cashflows),
                    "Waterfall": recap_waterfall,
                }

    exits: dict[str, dict] = {}
    for path in path_names:
        base_case = scenarios[path][5]
        exits[path] = {
            "EV": base_case["EV"],
            "NetExitEquity": base_case["NetExitEquity"],
            "GrossIRR": base_case["GrossIRR"],
            "MOIC": base_case["MOIC"],
            "NetLPIRR": base_case["NetLPIRR"],
            "NetLPMOIC": base_case["NetLPMOIC"],
            "NetLPDistributions": base_case["NetLPDistributions"],
            "ExitDate": base_case["ExitDate"],
            "GrossCashFlows": base_case["GrossCashFlows"],
        }
    exits["Secondary Buyout"]["NextBuyer"] = feasibility
    exits["Dual-Track IPO"]["LockupSchedule"] = [
        {"Percent": share, "ReleaseDays": release_days}
        for share, release_days in ipo_lockup_schedule
    ]

    timing = []
    timing_by_path = []
    for hold in (3, 4, 5, 6):
        case = scenarios["Secondary Buyout"][hold]
        timing.append({
            "HoldYear": hold,
            "GrossIRR": case["GrossIRR"],
            "NetLPIRR": case["NetLPIRR"],
            "MOIC": case["MOIC"],
            "NetLPMOIC": case["NetLPMOIC"],
            "NetLPDistributions": case["NetLPDistributions"],
            "ExitDate": case["ExitDate"],
        })
        for path in path_names:
            path_case = scenarios[path][hold]
            timing_by_path.append({
                "Path": path,
                "HoldYear": hold,
                "GrossIRR": path_case["GrossIRR"],
                "NetLPIRR": path_case["NetLPIRR"],
                "MOIC": path_case["MOIC"],
                "NetLPMOIC": path_case["NetLPMOIC"],
                "NetLPDistributions": path_case["NetLPDistributions"],
                "ExitDate": path_case["ExitDate"],
            })

    recap_comparison = []
    for path in path_names:
        for hold in (3, 4, 5, 6):
            base_case = scenarios[path][hold]
            recap_case = recap_scenarios.get(path, {}).get(hold)
            recap_comparison.append({
                "Path": path,
                "HoldYear": hold,
                "BaseExitEquity": base_case["NetExitEquity"],
                "PostRecapExitEquity": (
                    recap_case["NetExitEquity"] if recap_case else base_case["NetExitEquity"]
                ),
                "BaseNetLPIRR": base_case["NetLPIRR"],
                "PostRecapNetLPIRR": recap_case["NetLPIRR"] if recap_case else base_case["NetLPIRR"],
                "BaseNetLPMOIC": base_case["NetLPMOIC"],
                "PostRecapNetLPMOIC": (
                    recap_case["NetLPMOIC"] if recap_case else base_case["NetLPMOIC"]
                ),
                "NetLPIRRUpliftBps": (
                    (recap_case["NetLPIRR"] - base_case["NetLPIRR"]) * 10_000
                    if recap_case else 0.0
                ),
                "RecapDistribution": recap_proceeds if recap_case else 0.0,
            })

    base_waterfall = waterfalls["Strategic Trade Sale"][5]
    recap_year5 = recap_scenarios.get("Strategic Trade Sale", {}).get(5)
    recap = {
        "Enabled": recap_enabled,
        "Proceeds": recap_proceeds,
        "PercentInitialEquityDeRisked": recap_proceeds / sponsor_entry,
        "IRRUpliftBps": (
            (recap_year5["NetLPIRR"] - base_waterfall["NetLPIRR"]) * 10_000
            if recap_year5 else 0.0
        ),
        "InterestCoverage": recap_coverage,
        "TargetDebt": target_debt,
        "PostRecapSchedule": recap_schedule,
        "Comparison": recap_comparison,
        "Year5BaseNetLPIRR": base_waterfall["NetLPIRR"],
        "Year5PostRecapNetLPIRR": (
            recap_year5["NetLPIRR"] if recap_year5 else base_waterfall["NetLPIRR"]
        ),
        "Year5BaseExitEquity": scenarios["Strategic Trade Sale"][5]["NetExitEquity"],
        "Year5PostRecapExitEquity": (
            recap_year5["NetExitEquity"]
            if recap_year5
            else scenarios["Strategic Trade Sale"][5]["NetExitEquity"]
        ),
    }

    return {
        "exits": exits,
        "timing": timing,
        "timing_by_path": timing_by_path,
        "recap": recap,
        "waterfall": base_waterfall,
        "waterfalls": waterfalls,
        "recap_waterfalls": recap_scenarios,
        "exit_scenarios": scenarios,
        "recap_scenarios": recap_scenarios,
        "entry_date": entry.isoformat(),
        "base_multiple": base_multiple,
        "sbo_feasibility": feasibility,
    }
