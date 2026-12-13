"""Synthetic Phase 7 stochastic optimization demonstration."""

import json
from datetime import date
from decimal import Decimal
import math

from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
from sprint3.optimization.cost_and_uncertainty.cost_calculator import calculate_scenario_demurrage
from sprint3.optimization.independent_verification.oracle import verify_stochastic_milp_result
from sprint3.optimization.cargo_request.schemas import (
    BookingAlternative,
    BookingOption,
    CargoRequest,
    CongestionScenario,
    DataClassification,
    DataStatus,
    DependencePolicy,
    ExpectedCostBreakdown,
    FeasibilityStatus,
    Provenance,
    RiskMetrics,
    ScenarioCostBreakdown,
    StochasticCandidatePlan,
    StochasticOptimizationInput,
    ValidationMode,
)
from sprint3.optimization.cost_and_uncertainty.scenario_generator import (
    generate_joint_scenarios,
    generate_three_point_freight_scenarios,
)
from sprint3.optimization.optimization.stochastic_solver import calculate_risk_metrics, solve_stochastic


def build_request(
    assessment, cargo, spot, forecast30, forecast60, *,
    severe_wait=6.0, severe_probability=0.10, demurrage_rate=1000.0,
    laytime_days=10.0, booking_offsets=(0, 30, 60), delivery_days=80,
):
    dmt = cargo.quantity_tonnes * (1 - cargo.moisture_percent / 100)
    freight = generate_three_point_freight_scenarios(forecast30)
    provenance = Provenance(
        "Synthetic demonstration assumptions; no approved port tariff",
        DataStatus.ASSUMED,
        effective_from=assessment,
    )
    congestion = (
        CongestionScenario("normal", "Paradip", 0, 0.80 - severe_probability, provenance, "synthetic_demo", "synthetic"),
        CongestionScenario("moderate", "Paradip", 3, 0.20, provenance, "synthetic_demo", "synthetic"),
        CongestionScenario("severe", "Paradip", severe_wait, severe_probability, provenance, "synthetic_demo", "synthetic"),
    )
    joints = generate_joint_scenarios(
        freight,
        congestion,
        dependence_policy=DependencePolicy.INDEPENDENCE,
        provenance_reference="Synthetic development assumption: independence",
    )

    all_options = (
        BookingOption("book-now", 0, BookingAlternative.NOW, spot_freight_rate=spot),
        BookingOption("book-30", 30, BookingAlternative.AFTER_30_DAYS, forecast=forecast30),
        BookingOption("book-60", 60, BookingAlternative.AFTER_60_DAYS, forecast=forecast60),
    )
    options = tuple(option for option in all_options if option.booking_offset_days in booking_offsets)

    candidates = []
    for option in options:
        scenario_costs = []
        for joint in joints:
            if option.booking_alternative is BookingAlternative.NOW:
                freight_rate = spot
            elif option.booking_alternative is BookingAlternative.AFTER_30_DAYS:
                freight_rate = (
                    joint.freight_scenario.forecast.q10_calibrated
                    if joint.freight_scenario.quantile_id == "q10"
                    else joint.freight_scenario.forecast.q50
                    if joint.freight_scenario.quantile_id == "q50"
                    else joint.freight_scenario.forecast.q90_calibrated
                )
            else:
                quantile = {
                    "q10": forecast60.q10_calibrated,
                    "q50": forecast60.q50,
                    "q90": forecast60.q90_calibrated,
                }[joint.freight_scenario.quantile_id]
                freight_rate = quantile
            freight_cost = float(Decimal(str(dmt)) * freight_rate)
            wait_days = joint.congestion_scenario.wait_days
            counted_days = 4.0 + wait_days
            demurrage_days, demurrage_cost = calculate_scenario_demurrage(
                counted_days, laytime_days, demurrage_rate, waiting_counts_toward_laytime=True
            )
            # Fixed synthetic 7-day voyage plus four days of port work and scenario waiting.
            on_time = option.booking_offset_days + 7 + counted_days <= delivery_days
            congestion_cost = wait_days * 800.0
            base_nonfreight = 15_000.0
            total = freight_cost + base_nonfreight + congestion_cost + demurrage_cost
            scenario_costs.append(
                ScenarioCostBreakdown(
                    scenario_id=joint.joint_scenario_id,
                    probability_weight=joint.probability_weight,
                    freight_cost=freight_cost,
                    port_charges=5_000.0,
                    handling_cost=5_000.0,
                    tidal_waiting_cost=0.0,
                    congestion_waiting_cost=congestion_cost,
                    demurrage_cost=demurrage_cost,
                    lighterage_cost=0.0,
                    transshipment_cost=0.0,
                    onward_delivery_cost=5_000.0,
                    other_cost=0.0,
                    total_cost=total,
                    currency="USD",
                    demurrage_days=demurrage_days,
                    feasible=on_time,
                    rejection_reasons=() if on_time else ("Synthetic delivery deadline exceeded.",),
                )
            )
        expected_freight = sum(
            item.probability_weight * item.freight_cost for item in scenario_costs
        )
        expected_demurrage = sum(
            item.probability_weight * item.demurrage_cost for item in scenario_costs
        )
        expected_total = sum(
            item.probability_weight * item.total_cost for item in scenario_costs
        )
        cost_breakdown = ExpectedCostBreakdown(
            expected_total_cost=expected_total,
            expected_freight_cost=expected_freight,
            expected_demurrage=expected_demurrage,
            currency="USD",
            scenario_costs=tuple(scenario_costs),
        )
        risk = calculate_risk_metrics(scenario_costs)
        on_time = all(cost.feasible or cost.probability_weight == 0 for cost in scenario_costs)
        candidates.append(
            StochasticCandidatePlan(
                candidate_id=option.option_id,
                complete_plan={
                    "mode": "direct",
                    "booking_offset_days": option.booking_offset_days,
                },
                booking_option=option,
                cost_breakdown=cost_breakdown,
                risk_metrics=risk,
                feasibility_status=FeasibilityStatus.FEASIBLE if on_time else FeasibilityStatus.INFEASIBLE,
                rejection_reasons=() if on_time else ("Synthetic delivery deadline exceeded.",),
                classification=DataClassification.SYNTHETIC,
            )
        )

    return StochasticOptimizationInput(
        cargo=cargo,
        candidate_plans=tuple(candidates),
        freight_scenarios=freight,
        congestion_scenarios=congestion,
        joint_scenarios=joints,
        booking_options=options,
        evaluation_date=assessment,
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
        dependence_policy=DependencePolicy.INDEPENDENCE,
    )


def main() -> None:
    assessment = date(2025, 9, 1)
    cargo = CargoRequest("PH7-SYNTHETIC-1", 10_000.0, "coking_coal", "WMT", 8.0)
    adapter = FrozenForecastAdapter()
    forecast30, forecast60 = (
        adapter.predict_distribution("AUS-HYD-PRD", "Panamax", "coking_coal", assessment, horizon)
        for horizon in (30, 60)
    )
    request = build_request(assessment, cargo, Decimal("52.00"), forecast30, forecast60)
    result = solve_stochastic(request)
    oracle = verify_stochastic_milp_result(request, result)
    ordered = sorted(
        request.candidate_plans,
        key=lambda item: item.cost_breakdown.expected_total_cost,
    )
    selected = result.selected_plan
    output = {
        "contract_version": "sprint3-phase7-demo-v1",
        "evidence_classification": "synthetic development evidence",
        "operational_recommendation": False,
        "assessment_date": assessment.isoformat(),
        "model": {
            "identifier": adapter.model.model_identifier if hasattr(adapter.model, "model_identifier") else "frozen LightGBM",
            "sha256": adapter.model_sha256,
            "calibration_sha256": adapter.calibration_sha256,
            "feature_contract_sha256": adapter.feature_contract_sha256,
        },
        "assumptions": {
            "freight_weights": {"q10": 0.30, "q50": 0.40, "q90": 0.30},
            "dependence_policy": "synthetic independence",
            "congestion": "synthetic 0/3/6 day values; not an operational tariff",
            "spot_freight": "synthetic only; not a market quote",
            "delivery_deadline_policy": "scenario counted time is synthetic",
        },
        "optimization": {
            "status": result.status.value,
            "selected_booking": selected.booking_option.option_id if selected else None,
            "selected_candidate_id": selected.candidate_id if selected else None,
            "objective_usd": result.objective_value,
            "runner_up": ordered[1].candidate_id if len(ordered) > 1 else None,
            "runner_up_cost_usd": ordered[1].cost_breakdown.expected_total_cost if len(ordered) > 1 else None,
            "equivalent_optimal_candidate_ids": list(result.equivalent_optimal_candidate_ids),
        },
        "risk_metrics": (
            {
                "expected_cost": selected.risk_metrics.expected_cost,
                "minimum_scenario_cost": selected.risk_metrics.minimum_scenario_cost,
                "maximum_scenario_cost": selected.risk_metrics.maximum_scenario_cost,
                "probability_weighted_standard_deviation": selected.risk_metrics.probability_weighted_standard_deviation,
            }
            if selected else None
        ),
        "independent_oracle": {
            "verified": oracle.verified,
            "mismatches": list(oracle.mismatches),
        },
    }
    print(json.dumps(output, indent=2, sort_keys=True))
    if not oracle.verified:
        raise SystemExit("Stochastic oracle disagreement.")


if __name__ == "__main__":
    main()
