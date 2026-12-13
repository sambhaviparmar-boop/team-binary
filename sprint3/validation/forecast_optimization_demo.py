"""Synthetic end-to-end demonstration of frozen-forecast-informed direct selection."""

import json
from datetime import date

from sprint3.optimization.cost_and_uncertainty.cost_calculator import (
    calculate_forecast_informed_cost_scenarios,
    replace_freight_charge_with_forecast,
)
from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
from sprint3.optimization.independent_verification.oracle import verify_milp_result
from sprint3.optimization.cargo_request.schemas import DeterministicOptimizationInput, ValidationMode
from sprint3.optimization.optimization.solver import solve_deterministic
from sprint3.tests.deterministic_fixtures import (
    synthetic_cargo,
    synthetic_cost_input,
    prepare_one_plan,
)


def main() -> None:
    assessment = date(2025, 9, 1)
    cargo = synthetic_cargo(10_000)
    adapter = FrozenForecastAdapter()

    candidates = []
    forecasts = {}
    for port_name, vessel_class in (
        ("Paradip", "Panamax"),
        ("Paradip", "Capesize"),
        ("Visakhapatnam", "Panamax"),
        ("Visakhapatnam", "Capesize"),
    ):
        forecast = adapter.predict_distribution(
            "AUS-HYD-PRD" if port_name == "Paradip" else "AUS-HYD-VIZ",
            vessel_class,
            "coking_coal",
            assessment,
            30,
        )
        cost_input = replace_freight_charge_with_forecast(
            synthetic_cost_input(),
            forecast,
        )
        plan = prepare_one_plan(
            vessel_class=vessel_class,
            port_name=port_name,
            cargo=cargo,
            cost_input=cost_input,
        )
        candidates.append(plan)
        forecasts[plan.candidate_id] = forecast

    request = DeterministicOptimizationInput(
        cargo=cargo,
        candidate_plans=tuple(candidates),
        evaluation_date=date(2026, 12, 5),
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
    result = solve_deterministic(request)
    oracle = verify_milp_result(request, result)

    selected_forecast = (
        forecasts[result.selected_plan.candidate_id]
        if result.selected_plan is not None
        else None
    )
    quantile_scenarios = None
    if result.selected_plan is not None and selected_forecast is not None:
        quantile_scenarios = calculate_forecast_informed_cost_scenarios(
            cargo,
            selected_forecast,
            result.selected_plan.cost_breakdown,
        )

    output = {
        "contract_version": "sprint3-phase6-demo-v1",
        "evidence_classification": "synthetic development evidence",
        "operational_recommendation": False,
        "assessment_date": assessment.isoformat(),
        "cargo": {
            "quantity_wmt": cargo.quantity_tonnes,
            "moisture_percent": cargo.moisture_percent,
            "dmt_quantity": cargo.quantity_tonnes
            * (1 - cargo.moisture_percent / 100),
            "commodity": cargo.commodity,
        },
        "model": {
            "identifier": "FreightIQ frozen Capesize-inclusive quantile LightGBM",
            "sha256": adapter.model_sha256,
            "calibration_sha256": adapter.calibration_sha256,
            "calibration_provenance": adapter.calibration_provenance,
            "feature_contract_sha256": adapter.feature_contract_sha256,
        },
        "forecasts": [
            {
                "candidate_id": plan.candidate_id,
                "route_id": forecasts[plan.candidate_id].route_id,
                "vessel_class": forecasts[plan.candidate_id].vessel_class,
                "commodity": forecasts[plan.candidate_id].commodity,
                "horizon_days": forecasts[plan.candidate_id].horizon_days,
                "q10_calibrated": float(
                    forecasts[plan.candidate_id].q10_calibrated
                ),
                "q50": float(forecasts[plan.candidate_id].q50),
                "q90_calibrated": float(
                    forecasts[plan.candidate_id].q90_calibrated
                ),
                "rate_unit": "USD/DMT",
                "latest_observation_date": forecasts[
                    plan.candidate_id
                ].latest_observation_date.isoformat(),
                "data_classification": "synthetic",
            }
            for plan in candidates
        ],
        "optimization": {
            "status": result.status.value,
            "solver": result.solver_name,
            "solver_version": result.solver_version,
            "selected_candidate_id": (
                result.selected_plan.candidate_id
                if result.selected_plan is not None
                else None
            ),
            "q50_objective_usd": result.objective_value,
            "equivalent_optimal_candidate_ids": list(
                result.equivalent_optimal_candidate_ids
            ),
            "rejected_candidates": [
                {
                    "candidate_id": plan.candidate_id,
                    "status": plan.physical_feasibility.status.value,
                }
                for plan in result.rejected_candidates
            ],
        },
        "selected_quantile_cost_scenarios": (
            [
                {
                    "name": scenario.name,
                    "freight_rate_usd_per_dmt": float(
                        scenario.freight_rate_usd_per_dmt
                    ),
                    "freight_cost_usd": float(scenario.freight_cost_usd),
                    "non_freight_cost_usd": float(
                        scenario.non_freight_cost_usd
                    ),
                    "total_cost_usd": float(scenario.total_cost_usd),
                }
                for scenario in quantile_scenarios.scenarios
            ]
            if quantile_scenarios is not None
            else None
        ),
        "independent_oracle": {
            "verified": oracle.verified,
            "mismatches": list(oracle.mismatches),
        },
        "limitations": [
            "Historical 2025 forecasts are synthetic test evidence, not current market forecasts.",
            "Illustrative vessel particulars and port/handling/waiting/demurrage charges are synthetic.",
            "Q10/Q50/Q90 total costs are illustrative freight-rate scenarios, not calibrated portfolio intervals.",
            "Phase 6 does not implement stochastic weights, congestion, CVaR or booking-time optimization.",
        ],
    }
    print(json.dumps(output, indent=2, sort_keys=True))
    if not oracle.verified:
        raise SystemExit("Forecast-informed result did not match the independent oracle.")


if __name__ == "__main__":
    main()
