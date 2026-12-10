import pytest

from optimization.api_contract import build_recommendation_response


def test_recommendation_json_rejects_nan_and_infinity():
    explanation = {
        "solver_status": "optimal",
        "selected_plan": None,
        "expected_cost": float("nan"),
        "cost_breakdown": (),
        "constraint_explanations": (),
        "binding_constraints": (),
        "alternatives": (),
        "runner_up": None,
        "rejected_candidates": (),
        "assumptions": (),
        "warnings": (),
    }
    response = build_recommendation_response(
        request_id="r1", run_id="run1", explanation=explanation, currency="USD"
    )
    with pytest.raises(ValueError, match="NaN|Infinity"):
        response.to_json()


def test_recommendation_json_null_handling_and_operational_gate():
    explanation = {
        "solver_status": "infeasible",
        "selected_plan": None,
        "expected_cost": None,
        "cost_breakdown": (),
        "constraint_explanations": (),
        "binding_constraints": (),
        "alternatives": (),
        "runner_up": None,
        "rejected_candidates": (),
        "assumptions": (),
        "warnings": ("No feasible plan.",),
    }
    response = build_recommendation_response(
        request_id="r1", run_id="run1", explanation=explanation, currency="USD"
    )
    payload = response.to_json_compatible()
    assert payload["selected_plan"] is None
    assert payload["expected_cost"] is None
    assert payload["operational_ready"] is False
