"""Interface for explainable, provenance-preserving optimization output."""

from __future__ import annotations

from datetime import date, datetime
import math
from typing import Mapping, Protocol

from sprint3.optimization.freight_forecasting.published_forecast_adapter import PublishedForecast
from sprint3.optimization.cargo_request.schemas import (
    CostBreakdown,
    DeterministicOptimizationInput,
    OptimizationResult,
    StochasticOptimizationResult,
)


class ResultExplainer(Protocol):
    def explain(self, *, result: Mapping[str, object]) -> Mapping[str, object]: ...


def explain_deterministic_result(
    request: DeterministicOptimizationInput,
    result: OptimizationResult,
) -> dict[str, object]:
    """Serialize explainability derived only from an actual deterministic solver result."""
    selected = result.selected_plan
    feasible_ids = set(result.feasible_candidate_ids)
    selected_id = selected.candidate_id if selected is not None else None

    constraint_explanations: list[dict[str, object]] = []
    binding: list[str] = []
    if selected is not None:
        for detail in selected.physical_feasibility.constraints:
            margin = detail.margin
            active = False
            if margin is not None and abs(float(margin)) <= 1e-9:
                active = True
                binding.append(detail.constraint_name)
            constraint_explanations.append({
                "constraint_id": detail.constraint_name,
                "name": detail.constraint_name,
                "actual_value": detail.actual_value,
                "allowed_value": detail.allowed_value,
                "unit": detail.unit,
                "margin": margin,
                "status": detail.status.value,
                "source_provenance": detail.data_provenance,
                "active": active,
            })

    alternatives: list[dict[str, object]] = []
    feasible_candidates = [
        plan for plan in result.candidate_plans
        if plan.candidate_id in feasible_ids
    ]
    for plan in feasible_candidates:
        if plan.candidate_id == selected_id:
            continue
        cost = plan.cost_breakdown.total_amount if plan.cost_breakdown is not None else None
        alternatives.append({
            "candidate_id": plan.candidate_id,
            "vessel": plan.vessel.vessel_class,
            "port": plan.port.port_id,
            "berth": plan.berth_id,
            "transportation_mode": "direct",
            "booking_offset": 0,
            "objective_cost": cost,
            "cost_difference_from_selected": (
                None if cost is None or selected is None
                else cost - selected.total_cost
            ),
            "equivalent_optimum": (
                plan.candidate_id in result.equivalent_optimal_candidate_ids
            ),
        })

    rejected: list[dict[str, object]] = []
    for plan in result.rejected_candidates:
        rejected.append({
            "candidate_id": plan.candidate_id,
            "vessel": plan.vessel.vessel_class,
            "port": plan.port.port_id,
            "berth": plan.berth_id,
            "transportation_mode": "direct",
            "booking_offset": 0,
            "rejection_classification": plan.physical_feasibility.status.value,
            "reasons": list(plan.physical_feasibility.rejection_reasons),
        })

    cost_lines: list[dict[str, object]] = []
    if selected is not None:
        for line in selected.cost_breakdown.lines:
            cost_lines.append({
                "cost_code": line.cost_code,
                "quantity": line.quantity,
                "quantity_unit": line.quantity_unit,
                "unit_rate": line.unit_rate,
                "rate_unit": line.rate_unit,
                "amount": line.amount,
                "currency": line.currency,
                "scope_id": line.scope_id,
                "source_tag": line.source_tag,
                "verification_status": line.verification_status,
            })

    runner_up = None
    for alternative in alternatives:
        if alternative["equivalent_optimum"]:
            continue
        if alternative["objective_cost"] is not None:
            if runner_up is None or alternative["objective_cost"] < runner_up["objective_cost"]:
                runner_up = alternative

    return {
        "solver_status": result.status.value,
        "selected_plan": (
            None
            if selected is None
            else {
                "candidate_id": selected.candidate_id,
                "vessel_id": selected.vessel_id,
                "vessel_class": selected.vessel_class,
                "port_id": selected.port_id,
                "berth_id": selected.berth_id,
                "transportation_mode": "direct",
                "booking_offset": 0,
                "cargo_quantity_tonnes": selected.cargo_quantity_tonnes,
                "cargo_basis": selected.cargo_basis.value,
            }
        ),
        "expected_cost": result.objective_value,
        "cost_breakdown": cost_lines,
        "constraint_explanations": constraint_explanations,
        "binding_constraints": binding,
        "alternatives": alternatives,
        "runner_up": runner_up,
        "rejected_candidates": rejected,
        "equivalent_optimal_candidate_ids": list(result.equivalent_optimal_candidate_ids),
        "oracle_verification": None,
        "assumptions": [
            "Deterministic complete-plan bounded candidate set.",
            "No global maritime network optimality claim.",
        ],
        "warnings": [
            "Synthetic development evidence only."
        ],
    }


def explain_stochastic_result(
    request,
    result: StochasticOptimizationResult,
    *,
    oracle_verification: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Serialize explainability from an actual bounded stochastic SCIP result."""
    selected = result.selected_plan
    alternatives: list[dict[str, object]] = []
    rejected: list[dict[str, object]] = []
    forecast_distributions: list[dict[str, object]] = []
    published_forecasts: dict[str, PublishedForecast] = {}
    scenario_costs: list[dict[str, object]] = []

    for candidate in result.candidate_plans:
        option = candidate.booking_option
        cost = candidate.cost_breakdown.expected_total_cost
        item = {
            "candidate_id": candidate.candidate_id,
            "booking_offset": option.booking_offset_days,
            "objective_cost": cost,
            "cost_difference_from_selected": (
                None
                if selected is None
                else cost - selected.cost_breakdown.expected_total_cost
            ),
            "equivalent_optimum": (
                candidate.candidate_id in result.equivalent_optimal_candidate_ids
            ),
        }
        if candidate.candidate_id == (
            selected.candidate_id if selected is not None else None
        ):
            continue
        if candidate.feasibility_status.value == "FEASIBLE":
            alternatives.append(item)
        else:
            rejected.append({
                "candidate_id": candidate.candidate_id,
                "rejection_classification": candidate.feasibility_status.value,
                "reasons": list(candidate.rejection_reasons),
            })

    for joint in request.joint_scenarios:
        forecast = joint.freight_scenario.forecast
        if isinstance(forecast, PublishedForecast):
            published_forecasts.setdefault(forecast.forecast_id, forecast)
        elif forecast is not None:
            forecast_distributions.append({
                "route_id": forecast.route_id,
                "vessel_class": forecast.vessel_class,
                "commodity": forecast.commodity,
                "assessment_date": forecast.as_of_date.isoformat(),
                "target_date": forecast.target_date.isoformat(),
                "horizon_days": forecast.horizon_days,
                "q10_calibrated": float(forecast.q10_calibrated),
                "q50": float(forecast.q50),
                "q90_calibrated": float(forecast.q90_calibrated),
                "rate_unit": forecast.rate_unit,
                "model_sha256": forecast.model_sha256,
                "observation_source": forecast.observation_source,
            })

    for option in request.booking_options:
        forecast = option.forecast
        if isinstance(forecast, PublishedForecast):
            published_forecasts.setdefault(forecast.forecast_id, forecast)
    forecast_distributions.extend(
        forecast.recommendation_evidence() for forecast in published_forecasts.values()
    )

    if selected is not None:
        for cost in selected.cost_breakdown.scenario_costs:
            scenario_costs.append({
                "scenario_id": cost.scenario_id,
                "probability_weight": cost.probability_weight,
                "freight_cost": cost.freight_cost,
                "port_charges": cost.port_charges,
                "handling_cost": cost.handling_cost,
                "tidal_waiting_cost": cost.tidal_waiting_cost,
                "congestion_waiting_cost": cost.congestion_waiting_cost,
                "demurrage_cost": cost.demurrage_cost,
                "lighterage_cost": cost.lighterage_cost,
                "transshipment_cost": cost.transshipment_cost,
                "onward_delivery_cost": cost.onward_delivery_cost,
                "other_cost": cost.other_cost,
                "total_cost": cost.total_cost,
                "currency": cost.currency,
                "demurrage_days": cost.demurrage_days,
                "feasible": cost.feasible,
            })

    runner_up = None
    for item in alternatives:
        if item["equivalent_optimum"]:
            continue
        if item["objective_cost"] is not None:
            if runner_up is None or item["objective_cost"] < runner_up["objective_cost"]:
                runner_up = item

    return {
        "solver_status": result.status.value,
        "selected_plan": (
            None
            if selected is None
            else {
                "candidate_id": selected.candidate_id,
                "booking_offset": selected.booking_option.booking_offset_days,
                "booking_alternative": selected.booking_option.booking_alternative.value,
                "transportation_mode": "complete_plan",
            }
        ),
        "expected_cost": result.objective_value,
        "cost_breakdown": (
            [] if selected is None
            else [{
                "cost_code": f"expected_{code}",
                "amount": math.fsum(
                    getattr(cost, field) * cost.probability_weight
                    for cost in selected.cost_breakdown.scenario_costs
                ),
                "currency": selected.cost_breakdown.currency,
            } for code, field in (
                ("freight", "freight_cost"), ("port_charges", "port_charges"),
                ("handling", "handling_cost"), ("tidal_waiting", "tidal_waiting_cost"),
                ("congestion_waiting", "congestion_waiting_cost"), ("demurrage", "demurrage_cost"),
                ("lighterage", "lighterage_cost"), ("transshipment", "transshipment_cost"),
                ("onward_delivery", "onward_delivery_cost"), ("other", "other_cost"),
            )] + [{
                "cost_code": "expected_total",
                "amount": selected.cost_breakdown.expected_total_cost,
                "currency": selected.cost_breakdown.currency,
            }]
        ),
        "scenario_costs": scenario_costs,
        "forecast_distributions": forecast_distributions,
        "risk_metrics": (
            None
            if selected is None
            else {
                "expected_cost": selected.risk_metrics.expected_cost,
                "minimum_scenario_cost": selected.risk_metrics.minimum_scenario_cost,
                "maximum_scenario_cost": selected.risk_metrics.maximum_scenario_cost,
                "expected_freight_cost": selected.risk_metrics.expected_freight_cost,
                "expected_demurrage": selected.risk_metrics.expected_demurrage,
                "probability_weighted_standard_deviation":
                    selected.risk_metrics.probability_weighted_standard_deviation,
                "probability_of_exceeding_budget":
                    selected.risk_metrics.probability_of_exceeding_budget,
            }
        ),
        "constraint_explanations": [],
        "binding_constraints": [],
        "alternatives": alternatives,
        "runner_up": runner_up,
        "rejected_candidates": rejected,
        "equivalent_optimal_candidate_ids": list(result.equivalent_optimal_candidate_ids),
        "oracle_verification": dict(oracle_verification or {}),
        "assumptions": [
            "Bounded complete-plan stochastic selection.",
            "No recourse after scenario realization.",
        ],
        "warnings": [
            "Discrete scenario extrema are not calibrated confidence bounds.",
            "Synthetic development evidence only unless source provenance is operational.",
        ],
    }
