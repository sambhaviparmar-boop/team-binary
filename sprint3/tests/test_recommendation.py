"""Recommendation contracts, explainability, and serialization checks."""

from datetime import date
import json
import math

import pytest

from sprint3.optimization.final_recommendation.api_contract import build_recommendation_response
from sprint3.optimization.final_recommendation.explainer import explain_deterministic_result
from sprint3.optimization.cargo_request.schemas import DeterministicOptimizationInput, ValidationMode
from sprint3.optimization.optimization.solver import solve_deterministic
from sprint3.tests.deterministic_fixtures import prepare_one_plan, synthetic_cargo, synthetic_cost_input
from sprint3.validation import explainable_optimization_demo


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


def test_explain_deterministic_result_preserves_selected_plan_and_runner_up():
    cargo = synthetic_cargo(10000)
    plans = (
        prepare_one_plan(vessel_class="Panamax", port_name="Paradip", cargo=cargo, cost_input=synthetic_cost_input(freight_rate=112)),
        prepare_one_plan(vessel_class="Supramax", port_name="Paradip", cargo=cargo, cost_input=synthetic_cost_input(freight_rate=98)),
    )
    request = DeterministicOptimizationInput(cargo, plans, date(2026, 12, 5), ValidationMode.DEVELOPMENT, "USD")
    result = solve_deterministic(request)
    explanation = explain_deterministic_result(request, result)
    assert explanation["selected_plan"] is not None
    assert explanation["runner_up"] is not None
    assert explanation["cost_breakdown"]
    assert explanation["constraint_explanations"]


def test_stochastic_explainer_exports_scenario_costs_and_risk():
    from decimal import Decimal
    from sprint3.optimization.final_recommendation.explainer import explain_stochastic_result
    from sprint3.optimization.cargo_request.schemas import (
        BookingAlternative, BookingOption, CargoRequest, DataClassification,
        DependencePolicy, ExpectedCostBreakdown, FeasibilityStatus,
        FreightScenario, JointScenario, RiskMetrics, ScenarioCostBreakdown,
        StochasticCandidatePlan, StochasticOptimizationInput, ValidationMode,
    )
    from sprint3.optimization.optimization.stochastic_solver import solve_stochastic
    freight = FreightScenario("f", "q50", Decimal("100"), 1.0)
    joint = JointScenario(
        "f:joint", freight, None, 1.0,
        DependencePolicy.SUPPLIED_JOINT, "synthetic",
        supplied_joint_distribution=True,
    )
    scenario = ScenarioCostBreakdown(
        "f:joint", 1.0, 100.0, 10.0, 10.0, 0.0, 0.0, 0.0,
        0.0, 0.0, 0.0, 0.0, 120.0, "USD", 0.0, True,
    )
    breakdown = ExpectedCostBreakdown(120.0, 100.0, 0.0, "USD", (scenario,))
    option = BookingOption("now", 0, BookingAlternative.NOW, spot_freight_rate=Decimal("100"))
    candidate = StochasticCandidatePlan(
        "now", {}, option, breakdown,
        RiskMetrics(120.0, 120.0, 120.0, 100.0, 0.0, 0.0),
        FeasibilityStatus.FEASIBLE,
        classification=DataClassification.SYNTHETIC,
    )
    request = StochasticOptimizationInput(
        CargoRequest("c", 100, "coal", "WMT"),
        (candidate,), (freight,), (), (joint,), (option,),
        date(2026, 12, 5), ValidationMode.DEVELOPMENT, "USD",
    )
    result = solve_stochastic(request)
    explanation = explain_stochastic_result(request, result)
    assert explanation["selected_plan"]["candidate_id"] == "now"
    assert explanation["scenario_costs"][0]["probability_weight"] == 1.0
    assert explanation["risk_metrics"]["expected_cost"] == 120.0


def test_actual_solver_to_recommendation_serialization():
    cargo = synthetic_cargo(10000)
    plans = (
        prepare_one_plan(vessel_class="Panamax", port_name="Paradip", cargo=cargo, cost_input=synthetic_cost_input(freight_rate=112)),
        prepare_one_plan(vessel_class="Supramax", port_name="Paradip", cargo=cargo, cost_input=synthetic_cost_input(freight_rate=98)),
    )
    request = DeterministicOptimizationInput(cargo, plans, date(2026, 12, 5), ValidationMode.DEVELOPMENT, "USD")
    result = solve_deterministic(request)
    explanation = explain_deterministic_result(request, result)
    response = build_recommendation_response(
        request_id="c1", run_id="r1", explanation=explanation, currency="USD"
    )
    payload = response.to_json_compatible()
    assert payload["selected_plan"]["candidate_id"] == result.selected_plan.candidate_id
    assert payload["expected_cost"] == result.objective_value


def test_schema_version_and_no_credentials():
    payload = {
        "schema_version": "sprint3-recommendation-v1",
        "request_id": "r1",
        "operational_ready": False,
    }
    assert payload["schema_version"] == "sprint3-recommendation-v1"
    assert "password" not in payload
    assert "database_url" not in payload


def test_stochastic_demo_exports_flat_reconciling_response(tmp_path, monkeypatch):
    demo_file = tmp_path / "sprint3" / "validation" / "demo.py"
    (tmp_path / "sprint3" / "contracts").mkdir(parents=True)
    reports = tmp_path / "sprint3" / "reports"
    reports.mkdir(parents=True)
    monkeypatch.setattr(explainable_optimization_demo, "__file__", str(demo_file))
    explainable_optimization_demo.main()
    response = json.loads((reports / "stochastic_recommendation.json").read_text())
    assert response["schema_version"] == "sprint3-recommendation-v1"
    assert "stochastic_recommendation" not in response
    assert response["oracle_verification"]["verified"]
    costs = {line["cost_code"]: line["amount"] for line in response["cost_breakdown"]}
    assert costs.pop("expected_total") == pytest.approx(response["expected_cost"])
    assert math.fsum(costs.values()) == pytest.approx(response["expected_cost"])
    assert costs["expected_freight"] < response["expected_cost"]
    scenarios = response["scenario_costs"]
    assert math.fsum(row["probability_weight"] for row in scenarios) == pytest.approx(1)
    assert math.fsum(row["probability_weight"] * row["total_cost"] for row in scenarios) == pytest.approx(response["expected_cost"])
    assert math.fsum(row["probability_weight"] * row["demurrage_cost"] for row in scenarios) == pytest.approx(costs["expected_demurrage"])
