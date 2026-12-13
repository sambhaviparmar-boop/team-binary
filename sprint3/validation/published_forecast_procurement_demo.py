"""Replay the sealed 8 December research forecasts through Sprint 3 procurement."""

from dataclasses import asdict, replace
from datetime import datetime
from decimal import Decimal
import json
from math import isclose
from pathlib import Path

from psycopg import Error as DatabaseError

from FreightForcasting.automation.config import LOCAL_ZONE
from FreightForcasting.simulated_live.database.connection import ResearchTargetError
from FreightForcasting.simulated_live.forecast_contract import RESEARCH_ONLY
from sprint3.optimization.final_recommendation.api_contract import build_recommendation_response
from sprint3.optimization.reference_data.config import load_port_constraints, load_vessel_specs
from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.optimization.cost_and_uncertainty.cost_calculator import calculate_forecast_freight_cost
from sprint3.optimization.final_recommendation.explainer import explain_stochastic_result
from sprint3.optimization.independent_verification.oracle import verify_stochastic_milp_result
from sprint3.optimization.freight_forecasting.published_forecast_adapter import PublishedForecastAdapter
from sprint3.optimization.cargo_request.schemas import CargoRequest, FeasibilityStatus, ValidationMode
from sprint3.optimization.optimization.stochastic_solver import solve_stochastic
from sprint3.validation.stochastic_optimization_demo import build_request


PLANNING_AS_OF = datetime.fromisoformat("2026-12-08T11:15:00+05:30")
SCENARIO = ("AUS-HYD-PRD", "Capesize", "thermal_coal")
FIXTURES = Path(__file__).resolve().parents[2] / "sprint3/tests/fixtures"
SPOT_RATE_USD_DMT = Decimal("52.00")


def replay(adapter, *, vessel_class=SCENARIO[1], planning_as_of=None):
    planning_as_of = PLANNING_AS_OF if planning_as_of is None else planning_as_of
    assessment = planning_as_of.astimezone(LOCAL_ZONE).date()
    scenario = (SCENARIO[0], vessel_class, SCENARIO[2])
    forecasts = adapter.select_pair(
        scenario=scenario, origin=assessment, planning_as_of=planning_as_of, mode="research",
    )
    cargo = CargoRequest("published-procurement-replay", 10_000.0, scenario[2], "WMT", 8.0)
    dry_quantity = Decimal(str(cargo.quantity_tonnes)) * (
        1 - Decimal(str(cargo.moisture_percent)) / 100
    )
    vessel = next(
        record for record in load_vessel_specs(FIXTURES / "vessel_specs.toml")
        if record.vessel_class == vessel_class
    )
    port = next(
        record for record in load_port_constraints(FIXTURES / "port_berth_constraints.toml")
        if record.port_name == "Paradip"
    )
    physical, = evaluate_candidate_feasibility(
        cargo, (vessel,), (port,), evaluation_date=assessment, validation_mode=ValidationMode.DEVELOPMENT,
    )
    request = build_request(assessment, cargo, SPOT_RATE_USD_DMT, *forecasts)
    joint_quantiles = {
        joint.joint_scenario_id: joint.freight_scenario.quantile_id for joint in request.joint_scenarios
    }
    candidates = []
    for candidate in request.candidate_plans:
        option = candidate.booking_option
        for cost in candidate.cost_breakdown.scenario_costs:
            if option.forecast is None:
                expected = float(dry_quantity * SPOT_RATE_USD_DMT)
            else:
                quantile = joint_quantiles[cost.scenario_id]
                expected = calculate_forecast_freight_cost(cargo, option.forecast, quantile)
                rate = getattr(option.forecast, quantile)
                if not isclose(expected, float(dry_quantity * rate), rel_tol=1e-12):
                    raise AssertionError("Sprint 3 freight cost differs from the sealed rate and the DMT quantity.")
            if not isclose(cost.freight_cost, expected, rel_tol=1e-12):
                raise AssertionError("Candidate freight cost does not match its booking option.")
        if physical.status is not FeasibilityStatus.FEASIBLE:
            candidate = replace(
                candidate, feasibility_status=physical.status,
                rejection_reasons=candidate.rejection_reasons + physical.rejection_reasons,
            )
        candidates.append(candidate)

    request = replace(request, candidate_plans=tuple(candidates))
    result = solve_stochastic(request)
    oracle = verify_stochastic_milp_result(request, result)
    if not oracle.verified:
        raise AssertionError("Sprint 3 independent oracle disagrees with the result.")
    explanation = explain_stochastic_result(
        request, result, oracle_verification={"verified": oracle.verified, "mismatches": oracle.mismatches},
    )
    response = build_recommendation_response(
        request_id=cargo.request_id, run_id=f"published-{assessment}-{vessel_class}",
        explanation=explanation, currency="USD", oracle_verification=explanation["oracle_verification"],
        data_classification=RESEARCH_ONLY,
    )
    return {
        "classification": RESEARCH_ONLY,
        "planning_as_of": planning_as_of.isoformat(),
        "cargo": {"wmt": str(cargo.quantity_tonnes), "moisture_percent": str(cargo.moisture_percent),
                  "dmt": str(dry_quantity)},
        "assumptions": {
            "spot_usd_per_dmt": str(SPOT_RATE_USD_DMT),
            "freight_weights": {"q10": 0.30, "q50": 0.40, "q90": 0.30},
            "congestion_wait_days": {"normal": 0, "moderate": 3, "severe": 6},
            "congestion_weights": {"normal": 0.70, "moderate": 0.20, "severe": 0.10},
            "dependence": "Assumed freight-congestion independence and shared quantile ranks across horizons.",
            "schedule": "Synthetic seven-day voyage, four days of port work, and 80-day delivery window.",
            "costs": "Synthetic USD 15,000 fixed nonfreight cost, USD 800 per waiting day, "
                     "and USD 1,000 per demurrage day after ten laytime days.",
            "fixture": "Sprint 3 synthetic development vessel and berth assumptions.",
        },
        "physical": {
            "status": physical.status.value, "vessel_id": physical.vessel_id, "berth_id": physical.berth_id,
            "rejections": list(physical.rejection_reasons),
        },
        "booking_options": [
            {
                "candidate_id": item.candidate_id,
                "booking_offset_days": item.booking_option.booking_offset_days,
                "forecast_id": (
                    item.booking_option.forecast.forecast_id if item.booking_option.forecast else None
                ),
                "feasibility_status": item.feasibility_status.value,
                "rejection_reasons": list(item.rejection_reasons),
                "expected_cost_usd": item.cost_breakdown.expected_total_cost
                if item.feasibility_status is FeasibilityStatus.FEASIBLE else None,
                "risk_metrics": asdict(item.risk_metrics)
                if item.feasibility_status is FeasibilityStatus.FEASIBLE else None,
            }
            for item in result.candidate_plans
        ],
        "solver": {
            "name": result.solver_name, "version": result.solver_version,
            "status": result.status.value, "objective_usd": result.objective_value,
            "equivalent_optima": list(result.equivalent_optimal_candidate_ids),
        },
        "oracle": {
            "verified": oracle.verified, "mismatches": list(oracle.mismatches),
            "eligible_candidates": list(oracle.eligible_candidate_ids),
            "objective_usd": oracle.objective_value,
        },
        "recommendation": response.to_json_compatible(),
    }


def main():
    try:
        output = replay(PublishedForecastAdapter.from_environment())
    except (DatabaseError, ResearchTargetError, ValueError) as exc:
        print(json.dumps({
            "status": "blocked_data", "operational_ready": False,
            "classification": RESEARCH_ONLY, "reason": str(exc),
        }, indent=2))
        return 1
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
