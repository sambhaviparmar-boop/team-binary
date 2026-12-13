from dataclasses import replace
import random

import pytest

from sprint3.optimization.independent_verification.oracle import (
    enumerate_transportation_plans,
    verify_transportation_result,
)
from sprint3.optimization.cargo_request.schemas import FeasibilityStatus, SolverStatus
from sprint3.optimization.optimization.solver import solve_transportation_candidates
from sprint3.tests.transfer_fixtures import (
    direct_plan,
    lighterage_plan,
    transshipment_plan,
    transportation_request,
)


def test_complete_plan_scip_choice_matches_independent_oracle():
    request = transportation_request(
        direct_plan(candidate_id="direct"),
        lighterage_plan(candidate_id="lighterage"),
        transshipment_plan(candidate_id="transshipment"),
    )
    solved = solve_transportation_candidates(request)
    comparison = verify_transportation_result(request, solved)
    assert solved.status is SolverStatus.OPTIMAL
    assert solved.selected_plan.candidate_id == "direct"
    assert solved.runner_up_candidate_id is not None
    assert solved.constraint_count == 1
    assert solved.variable_count == 3
    assert comparison.verified


def test_equal_cost_complete_plans_use_lexicographic_tie_break():
    plan_z = direct_plan(candidate_id="z")
    plan_a = replace(plan_z, candidate_id="a")
    request = transportation_request(plan_z, plan_a)
    result = solve_transportation_candidates(request)
    comparison = verify_transportation_result(request, result)
    assert result.status is SolverStatus.OPTIMAL
    assert result.selected_plan.candidate_id == "a"
    assert result.equivalent_optimal_candidate_ids == ("a", "z")
    assert comparison.verified


def test_fixed_seed_bounded_cost_cases_match_exhaustive_enumeration():
    randomizer = random.Random(7312)
    plans = tuple(
        direct_plan(candidate_id=f"direct-{index:02d}", freight_rate=randomizer.uniform(40, 180))
        for index in range(12)
    )
    request = transportation_request(*plans)
    solved = solve_transportation_candidates(request)
    oracle = enumerate_transportation_plans(request)
    comparison = verify_transportation_result(request, solved)
    assert solved.status is SolverStatus.OPTIMAL
    assert solved.objective_value == pytest.approx(oracle.objective_value)
    assert solved.selected_plan.candidate_id in oracle.optimal_candidate_ids
    assert comparison.verified


def test_oracle_detects_a_forged_cost_line_even_when_total_matches_lines():
    direct = direct_plan()
    breakdown = direct.cost_breakdown
    first_line = replace(breakdown.lines[0], amount=breakdown.lines[0].amount + 10)
    forged_breakdown = replace(
        breakdown,
        lines=(first_line, *breakdown.lines[1:]),
        total_amount=breakdown.total_amount + 10,
    )
    forged = replace(direct, cost_breakdown=forged_breakdown)
    request = transportation_request(forged)
    solver_result = solve_transportation_candidates(request)
    comparison = verify_transportation_result(request, solver_result)
    assert solver_result.status is SolverStatus.OPTIMAL
    assert not comparison.verified
    assert any("cost line" in item.lower() for item in comparison.oracle_result.candidate_evaluations[0].reasons)


def test_solver_does_not_optimize_a_plan_with_transfer_loss():
    plan = lighterage_plan(loss_percent=1.0)
    request = transportation_request(plan)
    result = solve_transportation_candidates(request)
    assert result.status is SolverStatus.INFEASIBLE
    assert result.selected_plan is None
    assert result.rejected_candidates[0].feasibility_status is FeasibilityStatus.INFEASIBLE


def test_operational_mode_rejects_all_synthetic_transfer_sources():
    plan = direct_plan()
    request = replace(
        transportation_request(plan),
        validation_mode="operational",
    )
    result = solve_transportation_candidates(request)
    assert result.status is SolverStatus.UNSUPPORTED
    assert result.selected_plan is None


def test_solver_rejects_duplicate_candidate_ids():
    plan = direct_plan(candidate_id="duplicate")
    result = solve_transportation_candidates(transportation_request(plan, plan))
    assert result.status is SolverStatus.INVALID_INPUT


def test_tide_decision_eta_must_match_leg_arrival_in_solver_and_oracle():
    plan = direct_plan()
    waiting = plan.waiting_decisions[0]
    forged_waiting = replace(
        waiting,
        estimated_arrival_at=waiting.estimated_arrival_at.replace(
            minute=waiting.estimated_arrival_at.minute + 1
        ),
    )
    forged_plan = replace(plan, waiting_decisions=(forged_waiting,))
    request = transportation_request(forged_plan)

    solved = solve_transportation_candidates(request)
    oracle = enumerate_transportation_plans(request)

    assert solved.status is SolverStatus.UNSUPPORTED
    assert not oracle.feasible_candidate_ids
    assert any(
        any(term in reason.lower() for term in ("arrival", "schedule", "waiting"))
        for evaluation in oracle.candidate_evaluations
        for reason in evaluation.reasons
    )
