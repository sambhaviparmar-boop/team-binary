from dataclasses import replace
import random

import pytest

from sprint3.optimization.optimization import solver as solver_module
from sprint3.optimization.independent_verification.oracle import enumerate_direct_plans, verify_milp_result
from sprint3.optimization.cargo_request.schemas import (
    DataClassification,
    DeterministicOptimizationInput,
    FeasibilityStatus,
    SolverStatus,
    ValidationMode,
)
from sprint3.optimization.optimization.solver import (
    ScipUnavailableError,
    direct_candidate_id,
    prepare_direct_candidate_plans,
    solve_deterministic,
)
from sprint3.tests.deterministic_fixtures import (
    EVALUATION_DATE,
    expected_synthetic_cost,
    load_port,
    load_vessel,
    optimization_input,
    prepare_one_plan,
    synthetic_cargo,
    synthetic_cost_input,
)


def _plan_with_freight(rate: float, vessel_class: str = "Panamax"):
    return prepare_one_plan(
        vessel_class=vessel_class,
        cost_input=synthetic_cost_input(freight_rate=rate),
    )


def test_solver_selects_lower_cost_and_enforces_exactly_one_binary():
    expensive = _plan_with_freight(130)
    cheaper = _plan_with_freight(100, "Supramax")
    result = solve_deterministic(optimization_input(expensive, cheaper))

    assert result.status is SolverStatus.OPTIMAL
    assert result.selected_plan.candidate_id == cheaper.candidate_id
    assert result.variable_count == 2
    assert result.constraint_count == 1
    assert result.feasible_candidates == 2
    assert result.feasible_candidate_ids == (
        expensive.candidate_id,
        cheaper.candidate_id,
    )
    assert result.objective_value == pytest.approx(
        expected_synthetic_cost(cheaper.cargo, cheaper.cost_input)
    )


def test_solver_uses_lexical_candidate_id_for_equal_costs():
    first = _plan_with_freight(100, "Panamax")
    second = _plan_with_freight(100, "Supramax")

    result = solve_deterministic(optimization_input(second, first))

    expected_id = min(first.candidate_id, second.candidate_id)
    assert result.status is SolverStatus.OPTIMAL
    assert result.selected_plan.candidate_id == expected_id
    assert result.equivalent_optimal_candidate_ids == tuple(
        sorted((first.candidate_id, second.candidate_id))
    )


def test_physically_infeasible_candidate_is_rejected_with_reasons():
    infeasible = prepare_one_plan(
        vessel_class="Capesize",
        port_name="Paradip",
        cost_input=synthetic_cost_input(),
    )
    feasible = _plan_with_freight(100)

    result = solve_deterministic(optimization_input(infeasible, feasible))

    assert result.status is SolverStatus.OPTIMAL
    assert result.selected_plan.candidate_id == feasible.candidate_id
    assert infeasible.candidate_id in {
        plan.candidate_id for plan in result.rejected_candidates
    }
    reasons = result.diagnostics["candidate_rejection_reasons"][infeasible.candidate_id]
    assert any("beam" in reason.lower() for reason in reasons)


def test_all_physically_infeasible_candidates_return_infeasible():
    infeasible = prepare_one_plan(
        vessel_class="Capesize",
        port_name="Paradip",
        cost_input=synthetic_cost_input(),
    )

    result = solve_deterministic(optimization_input(infeasible))

    assert result.status is SolverStatus.INFEASIBLE
    assert result.selected_plan is None


def test_missing_cost_schedule_blocks_candidate_instead_of_zero_cost():
    plan = prepare_one_plan()

    result = solve_deterministic(optimization_input(plan))

    assert result.status is SolverStatus.INSUFFICIENT_DATA
    assert result.objective_value is None
    assert "Missing candidate cost input" in str(
        result.diagnostics["candidate_rejection_reasons"]
    )


def test_synthetic_candidate_is_rejected_in_operational_mode():
    plan = _plan_with_freight(100)
    request = replace(
        optimization_input(plan),
        validation_mode=ValidationMode.OPERATIONAL,
    )

    result = solve_deterministic(request)

    assert result.status is SolverStatus.UNSUPPORTED
    assert result.selected_plan is None
    assert result.candidate_plans[0].classification is DataClassification.SYNTHETIC


def test_solver_revalidates_instead_of_trusting_feasibility_flag():
    impossible = prepare_one_plan(
        vessel_class="Capesize",
        port_name="Paradip",
        cost_input=synthetic_cost_input(),
    )
    forged_feasibility = replace(
        impossible.physical_feasibility,
        status=FeasibilityStatus.FEASIBLE,
        constraints=(),
    )
    forged = replace(impossible, physical_feasibility=forged_feasibility)

    result = solve_deterministic(optimization_input(forged))

    assert result.status is SolverStatus.INFEASIBLE
    assert result.selected_plan is None


def test_oracle_independently_matches_feasible_set_objective_and_selection():
    plans = (
        _plan_with_freight(130),
        _plan_with_freight(100, "Supramax"),
        prepare_one_plan(
            vessel_class="Capesize",
            port_name="Paradip",
            cost_input=synthetic_cost_input(freight_rate=10),
        ),
    )
    request = optimization_input(*plans)
    result = solve_deterministic(request)

    oracle = enumerate_direct_plans(request)
    comparison = verify_milp_result(request, result)

    assert oracle.status is SolverStatus.OPTIMAL
    assert len(oracle.feasible_candidate_ids) == 2
    assert comparison.verified
    assert not comparison.mismatches


def test_oracle_does_not_trust_a_forged_phase3_feasibility_result():
    impossible = prepare_one_plan(
        vessel_class="Capesize",
        port_name="Paradip",
        cost_input=synthetic_cost_input(),
    )
    forged = replace(
        impossible,
        physical_feasibility=replace(
            impossible.physical_feasibility,
            status=FeasibilityStatus.FEASIBLE,
            constraints=(),
        ),
    )
    request = optimization_input(forged)

    oracle = enumerate_direct_plans(request)

    assert oracle.status is SolverStatus.INFEASIBLE
    assert oracle.candidate_evaluations[0].feasibility is FeasibilityStatus.INFEASIBLE


def test_scip_unavailable_is_reported_without_backend_substitution(monkeypatch):
    plan = _plan_with_freight(100)

    def unavailable():
        raise ScipUnavailableError("SCIP missing in test.")

    monkeypatch.setattr(solver_module, "create_scip_solver", unavailable)
    result = solve_deterministic(optimization_input(plan))

    assert result.status is SolverStatus.SOLVER_UNAVAILABLE
    assert result.selected_plan is None
    assert result.feasible_candidate_ids == (plan.candidate_id,)


def test_duplicate_candidate_ids_are_invalid_input():
    plan = _plan_with_freight(100)

    result = solve_deterministic(optimization_input(plan, plan))

    assert result.status is SolverStatus.INVALID_INPUT
    assert result.selected_plan is None


def test_fixed_seed_bounded_random_cost_instances_match_oracle():
    randomizer = random.Random(20260317)
    for _ in range(12):
        schedules = [
            _plan_with_freight(randomizer.randint(60, 180), vessel_class=vessel_class)
            for vessel_class in ("Handymax", "Supramax", "Panamax")
        ]
        request = optimization_input(*schedules)
        solved = solve_deterministic(request)
        checked = verify_milp_result(request, solved)
        assert checked.verified, checked.mismatches


@pytest.mark.parametrize(
    ("vessel_class", "port_name"),
    [
        ("Handymax", "Haldia"),
        ("Supramax", "Paradip"),
        ("Panamax", "Paradip"),
        ("Capesize", "Dhamra"),
    ],
)
def test_four_isolated_synthetic_vessel_port_pairs_are_enumerated(
    vessel_class, port_name
):
    vessel = load_vessel(vessel_class)
    port = load_port(port_name)
    cargo = synthetic_cargo()
    plans = prepare_direct_candidate_plans(
        cargo,
        (vessel,),
        (port,),
        {},
        evaluation_date=EVALUATION_DATE,
    )

    assert len(plans) == 1
    assert plans[0].candidate_id == direct_candidate_id(
        plans[0].physical_feasibility
    )
