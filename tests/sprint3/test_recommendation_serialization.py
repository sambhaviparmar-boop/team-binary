from datetime import date

from optimization.api_contract import build_recommendation_response
from optimization.explainer import explain_deterministic_result
from optimization.schemas import DeterministicOptimizationInput, ValidationMode
from optimization.solver import solve_deterministic
from tests.sprint3.deterministic_fixtures import prepare_one_plan, synthetic_cargo, synthetic_cost_input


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
