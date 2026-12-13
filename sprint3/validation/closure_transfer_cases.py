"""Run bounded synthetic physical alternatives and incremental price thresholds."""

from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path

from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
from sprint3.optimization.independent_verification.oracle import verify_stochastic_milp_result, verify_transportation_result
from sprint3.optimization.optimization.solver import solve_transportation_candidates
from sprint3.optimization.optimization.stochastic_solver import solve_stochastic
from sprint3.tests.deterministic_fixtures import synthetic_cargo
from sprint3.tests.transfer_fixtures import (
    direct_plan, lighterage_plan, tide_slot, transportation_request, transshipment_plan, vessel,
)
from sprint3.validation.stochastic_optimization_demo import build_request


def run():
    later = tide_slot()
    later = tide_slot(
        slot_id="synthetic-later-haldia-tide", allowable_draft_m=8.2,
        starts_at=later.window.starts_at + timedelta(hours=6),
        ends_at=later.window.ends_at + timedelta(hours=6),
    )
    waiting = direct_plan(candidate_id="wait-until-later-tide", selected_vessel=vessel("Panamax"), selected_slot=later)
    lighter = lighterage_plan()
    transshipment = transshipment_plan()
    selections = []
    for plans in ((waiting, lighter), (waiting, transshipment)):
        request = transportation_request(*plans)
        result = solve_transportation_candidates(request)
        verification = verify_transportation_result(request, result)
        if not verification.verified or result.selected_plan is None:
            raise ValueError(f"Unverified transfer threshold: {verification.mismatches}")
        selections.append(result.selected_plan.candidate_id)
    def threshold(plan, cost_code):
        variable = next(line for line in plan.cost_breakdown.lines if line.cost_code == cost_code)
        fixed = plan.cost_breakdown.total_amount - variable.amount
        return (waiting.cost_breakdown.total_amount - fixed) / variable.quantity
    adapter = FrozenForecastAdapter()
    origin = date(2025, 9, 1)
    f30, f60 = tuple(adapter.predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", origin, horizon,
    ) for horizon in (30, 60))
    cargo = synthetic_cargo()
    request = build_request(origin, cargo, Decimal("52"), f30, f60)
    result = solve_stochastic(request)
    verification = verify_stochastic_milp_result(request, result)
    if not verification.verified:
        raise ValueError(f"Unverified booking threshold: {verification.mismatches}")
    delayed = min(
        (candidate for candidate in request.candidate_plans if candidate.booking_option.booking_offset_days),
        key=lambda candidate: candidate.cost_breakdown.expected_total_cost,
    )
    immediate = request.candidate_plans[0].cost_breakdown
    dmt = cargo.quantity_tonnes * (1 - cargo.moisture_percent / 100)
    return {
        "classification": "synthetic; not a commercial tariff or S2 acceptance",
        "wait_cost_usd": waiting.cost_breakdown.total_amount,
        "later_tide_time": later.window.starts_at.isoformat(),
        "lighterage_cost_usd": lighter.cost_breakdown.total_amount,
        "lighterage_shortfall_wmt": lighter.lighterage_decision.lightered_quantity_wmt,
        "post_lighterage_draft_m": lighter.lighterage_decision.post_lighterage_draft_m,
        "selected_wait_vs_lighterage": selections[0],
        "selected_direct_vs_transshipment": selections[1],
        "transshipment_cost_usd": transshipment.cost_breakdown.total_amount,
        "lighterage_switch_usd_per_wmt": threshold(lighter, "lighterage"),
        "transshipment_switch_usd_per_wmt": threshold(transshipment, "transshipment"),
        "spot_switch_usd_per_dmt": (
            delayed.cost_breakdown.expected_total_cost
            - (immediate.expected_total_cost - immediate.expected_freight_cost)
        ) / dmt,
        "preferred_delay_days": delayed.booking_option.booking_offset_days,
        "oracle_verified": True,
    }


def main(*, report_dir: Path | None = None) -> None:
    result = json.dumps(run(), indent=2) + "\n"
    reports = report_dir or Path(__file__).resolve().parents[2] / "sprint3/reports"
    path = reports / "closure_transfer_thresholds.json"
    path.write_text(result)
    print(result, end="")


if __name__ == "__main__":
    main()
