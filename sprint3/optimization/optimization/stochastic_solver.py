"""Bounded complete-plan stochastic optimization using SCIP."""

from time import monotonic
import math
from typing import Mapping, Protocol, Sequence

from sprint3.optimization.cargo_request.schemas import (
    BookingOption,
    RiskMetrics,
    ScenarioCostBreakdown,
    StochasticCandidatePlan,
    StochasticOptimizationInput,
    StochasticOptimizationResult,
    SolverStatus,
)
from sprint3.optimization.optimization.solver import create_scip_solver


class StochasticSolver(Protocol):
    def solve(
        self,
        *,
        problem: Mapping[str, object],
        scenario_set: Mapping[str, object],
    ) -> Mapping[str, object]: ...


def generate_bounded_booking_candidate_ids(
    complete_plan_ids: Sequence[str],
    booking_options: Sequence[BookingOption],
) -> tuple[str, ...]:
    """Cross supplied complete transportation plans with supplied booking alternatives."""
    if not complete_plan_ids:
        raise ValueError("Complete transportation plan IDs are missing.")
    if not booking_options:
        raise ValueError("Booking alternatives are missing.")
    if len(set(complete_plan_ids)) != len(complete_plan_ids):
        raise ValueError("Complete transportation plan IDs must be unique.")
    ids: list[str] = []
    seen: set[str] = set()
    for plan_id in complete_plan_ids:
        for option in booking_options:
            candidate_id = f"{plan_id}::{option.option_id}"
            if candidate_id in seen:
                raise ValueError(f"Duplicate bounded candidate identifier: {candidate_id}")
            seen.add(candidate_id)
            ids.append(candidate_id)
    return tuple(ids)


def calculate_risk_metrics(
    scenario_costs: Sequence[ScenarioCostBreakdown],
    *,
    budget: float | None = None,
) -> RiskMetrics:
    if not scenario_costs:
        raise ValueError("At least one scenario cost is required.")
    weights = [cost.probability_weight for cost in scenario_costs]
    if not math.isclose(sum(weights), 1.0, rel_tol=0.0, abs_tol=1e-9):
        raise ValueError("Scenario probabilities must sum to one.")
    expected = sum(cost.probability_weight * cost.total_cost for cost in scenario_costs)
    variance = sum(
        cost.probability_weight * (cost.total_cost - expected) ** 2
        for cost in scenario_costs
    )
    expected_freight = sum(
        cost.probability_weight * cost.freight_cost for cost in scenario_costs
    )
    expected_demurrage = sum(
        cost.probability_weight * cost.demurrage_cost for cost in scenario_costs
    )
    probability_over_budget = None
    if budget is not None:
        probability_over_budget = sum(
            cost.probability_weight
            for cost in scenario_costs
            if cost.total_cost > budget
        )
    costs = [cost.total_cost for cost in scenario_costs]
    return RiskMetrics(
        expected_cost=expected,
        minimum_scenario_cost=min(costs),
        maximum_scenario_cost=max(costs),
        expected_freight_cost=expected_freight,
        expected_demurrage=expected_demurrage,
        probability_weighted_standard_deviation=math.sqrt(max(0.0, variance)),
        probability_of_exceeding_budget=probability_over_budget,
    )


def solve_stochastic(
    request: StochasticOptimizationInput,
) -> StochasticOptimizationResult:
    """Bounded SCIP selection over complete precomputed stochastic candidates."""
    started = monotonic()
    candidates = tuple(
        candidate
        for candidate in request.candidate_plans
        if isinstance(candidate, StochasticCandidatePlan)
    )
    if len(candidates) != len(request.candidate_plans):
        return StochasticOptimizationResult(
            status=SolverStatus.INSUFFICIENT_DATA,
            solver_name="SCIP",
            solver_version=None,
            objective_value=None,
            currency=request.currency,
            solve_duration_seconds=monotonic() - started,
            evaluated_candidates=len(request.candidate_plans),
            feasible_candidates=0,
            candidate_plans=tuple(),
            selected_plan=None,
            runner_up_candidate_id=None,
            runner_up_cost=None,
            equivalent_optimal_candidate_ids=tuple(),
            variable_count=0,
            constraint_count=0,
            diagnostics={
                "classification": "insufficient_data",
                "reason": "Candidate plans must be StochasticCandidatePlan records.",
            },
        )
    eligible: list[StochasticCandidatePlan] = []
    rejected_reasons: dict[str, tuple[str, ...]] = {}
    for candidate in candidates:
        reasons: list[str] = []
        if request.validation_mode.value == "operational":
            if candidate.classification.value != "operational":
                reasons.append("Operational evaluation rejects synthetic or insufficiently verified candidates.")
            if candidate.booking_option.verification_status != "verified" or candidate.booking_option.source_tag != "verified":
                reasons.append("Operational booking option lacks verified provenance.")
        if candidate.feasibility_status.value != "FEASIBLE":
            reasons.extend(candidate.rejection_reasons)
        scenario_weights = sum(
            cost.probability_weight
            for cost in candidate.cost_breakdown.scenario_costs
        )
        if not math.isclose(scenario_weights, 1.0, rel_tol=0.0, abs_tol=1e-9):
            reasons.append("Scenario probabilities do not sum to one.")
        for cost in candidate.cost_breakdown.scenario_costs:
            if cost.probability_weight > 0 and not cost.feasible:
                reasons.append(
                    f"Positive-probability scenario {cost.scenario_id} is infeasible."
                )
        recomputed_expected = sum(
            cost.probability_weight * cost.total_cost
            for cost in candidate.cost_breakdown.scenario_costs
        )
        if not math.isclose(
            recomputed_expected,
            candidate.cost_breakdown.expected_total_cost,
            rel_tol=1e-9,
            abs_tol=1e-8,
        ):
            reasons.append("Precomputed expected total cost differs from scenario arithmetic.")
        recomputed_freight = sum(
            cost.probability_weight * cost.freight_cost
            for cost in candidate.cost_breakdown.scenario_costs
        )
        if not math.isclose(
            recomputed_freight,
            candidate.cost_breakdown.expected_freight_cost,
            rel_tol=1e-9,
            abs_tol=1e-8,
        ):
            reasons.append("Precomputed expected freight cost differs from scenario arithmetic.")
        recomputed_demurrage = sum(
            cost.probability_weight * cost.demurrage_cost
            for cost in candidate.cost_breakdown.scenario_costs
        )
        if not math.isclose(
            recomputed_demurrage,
            candidate.cost_breakdown.expected_demurrage,
            rel_tol=1e-9,
            abs_tol=1e-8,
        ):
            reasons.append("Precomputed expected demurrage differs from scenario arithmetic.")
        if reasons:
            rejected_reasons[candidate.candidate_id] = tuple(reasons)
        else:
            eligible.append(candidate)
    if not eligible:
        return StochasticOptimizationResult(
            status=SolverStatus.INFEASIBLE,
            solver_name="SCIP",
            solver_version=None,
            objective_value=None,
            currency=request.currency,
            solve_duration_seconds=monotonic() - started,
            evaluated_candidates=len(candidates),
            feasible_candidates=0,
            candidate_plans=candidates,
            selected_plan=None,
            runner_up_candidate_id=None,
            runner_up_cost=None,
            equivalent_optimal_candidate_ids=tuple(),
            variable_count=len(candidates),
            constraint_count=1,
            diagnostics={
                "classification": "infeasible",
                "rejected_candidates": rejected_reasons,
            },
        )

    objective_by_id = {
        candidate.candidate_id: candidate.cost_breakdown.expected_total_cost
        for candidate in eligible
    }
    if len(set(objective_by_id)) != len(objective_by_id):
        raise ValueError("Stochastic candidate IDs must be unique.")
    try:
        solver = create_scip_solver()
    except Exception as error:
        return StochasticOptimizationResult(
            status=SolverStatus.SOLVER_UNAVAILABLE,
            solver_name="SCIP",
            solver_version=None,
            objective_value=None,
            currency=request.currency,
            solve_duration_seconds=monotonic() - started,
            evaluated_candidates=len(candidates),
            feasible_candidates=len(eligible),
            candidate_plans=candidates,
            selected_plan=None,
            runner_up_candidate_id=None,
            runner_up_cost=None,
            equivalent_optimal_candidate_ids=tuple(),
            variable_count=len(eligible),
            constraint_count=1,
            diagnostics={"classification": "solver_error", "reason": str(error)},
        )

    variables = {
        candidate_id: solver.BoolVar(f"x_{candidate_id}")
        for candidate_id in objective_by_id
    }
    constraint = solver.Constraint(1.0, 1.0)
    for variable in variables.values():
        constraint.SetCoefficient(variable, 1.0)
    objective = solver.Objective()
    for candidate_id, cost in objective_by_id.items():
        objective.SetCoefficient(variables[candidate_id], cost)
    objective.SetMinimization()
    status = solver.Solve()
    optimal_status = status in {0}
    if not optimal_status:
        return StochasticOptimizationResult(
            status=SolverStatus.NOT_SOLVED,
            solver_name="SCIP",
            solver_version=solver.SolverVersion(),
            objective_value=None,
            currency=request.currency,
            solve_duration_seconds=monotonic() - started,
            evaluated_candidates=len(candidates),
            feasible_candidates=len(eligible),
            candidate_plans=candidates,
            selected_plan=None,
            runner_up_candidate_id=None,
            runner_up_cost=None,
            equivalent_optimal_candidate_ids=tuple(),
            variable_count=len(eligible),
            constraint_count=1,
            diagnostics={"classification": "not_solved"},
        )
    minimum = min(objective_by_id.values())
    optimum_ids = tuple(
        sorted(
            candidate_id
            for candidate_id, cost in objective_by_id.items()
            if math.isclose(cost, minimum, rel_tol=1e-9, abs_tol=1e-8)
        )
    )
    selected_id = next(
        candidate_id
        for candidate_id in optimum_ids
        if variables[candidate_id].solution_value() > 0.5
    )
    selected = next(
        candidate for candidate in eligible
        if candidate.candidate_id == selected_id
    )
    runner_ids = sorted(
        (
            candidate_id
            for candidate_id in objective_by_id
            if candidate_id not in optimum_ids
        ),
        key=lambda candidate_id: (objective_by_id[candidate_id], candidate_id),
    )
    runner_up_id = runner_ids[0] if runner_ids else None
    runner_up_cost = objective_by_id[runner_up_id] if runner_up_id else None
    return StochasticOptimizationResult(
        status=SolverStatus.OPTIMAL,
        solver_name="SCIP",
        solver_version=solver.SolverVersion(),
        objective_value=minimum,
        currency=request.currency,
        solve_duration_seconds=monotonic() - started,
        evaluated_candidates=len(candidates),
        feasible_candidates=len(eligible),
        candidate_plans=candidates,
        selected_plan=selected,
        runner_up_candidate_id=runner_up_id,
        runner_up_cost=runner_up_cost,
        equivalent_optimal_candidate_ids=optimum_ids,
        variable_count=len(eligible),
        constraint_count=1,
        diagnostics={"probability_policy": request.dependence_policy.value},
    )
