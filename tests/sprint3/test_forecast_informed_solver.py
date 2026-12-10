from datetime import date

from optimization.cost_calculator import replace_freight_charge_with_forecast
from optimization.forecast_adapter import FrozenForecastAdapter
from optimization.oracle import verify_milp_result
from optimization.schemas import DeterministicOptimizationInput, ValidationMode
from optimization.solver import solve_deterministic
from tests.sprint3.deterministic_fixtures import (
    synthetic_cargo,
    synthetic_cost_input,
    prepare_one_plan,
)


def test_forecast_charge_reselects_lower_q50_direct_plan():
    cargo = synthetic_cargo()
    adapter = FrozenForecastAdapter()
    forecast = adapter.predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 30
    )
    plan = prepare_one_plan(
        vessel_class="Panamax",
        port_name="Paradip",
        cargo=cargo,
        cost_input=replace_freight_charge_with_forecast(
            synthetic_cost_input(freight_rate=100),
            forecast,
        ),
    )
    request = DeterministicOptimizationInput(
        cargo=cargo,
        candidate_plans=(plan,),
        evaluation_date=date(2026, 12, 5),
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
    result = solve_deterministic(request)
    comparison = verify_milp_result(request, result)
    assert result.status.value == "OPTIMAL"
    assert result.selected_plan.candidate_id == plan.candidate_id
    assert comparison.verified
