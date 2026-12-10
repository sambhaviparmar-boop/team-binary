from datetime import date

from optimization.explainer import explain_deterministic_result
from optimization.schemas import DeterministicOptimizationInput, ValidationMode
from optimization.solver import solve_deterministic
from tests.sprint3.deterministic_fixtures import prepare_one_plan, synthetic_cargo, synthetic_cost_input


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
    from optimization.explainer import explain_stochastic_result
    from optimization.schemas import (
        BookingAlternative, BookingOption, CargoRequest, DataClassification,
        DependencePolicy, ExpectedCostBreakdown, FeasibilityStatus,
        FreightScenario, JointScenario, RiskMetrics, ScenarioCostBreakdown,
        StochasticCandidatePlan, StochasticOptimizationInput, ValidationMode,
    )
    from optimization.stochastic_solver import solve_stochastic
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
