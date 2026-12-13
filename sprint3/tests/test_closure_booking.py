"""Rebuild affected stochastic scenarios before evaluating acceptance extensions."""
from datetime import date
from decimal import Decimal

import pytest

from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
from sprint3.optimization.independent_verification.oracle import verify_stochastic_milp_result
from sprint3.optimization.optimization.stochastic_solver import solve_stochastic
from sprint3.tests.deterministic_fixtures import synthetic_cargo
from sprint3.validation.stochastic_optimization_demo import build_request


def test_generated_congestion_booking_and_closure_inputs_reach_solver():
    origin = date(2025, 9, 1)
    adapter = FrozenForecastAdapter()
    forecasts = tuple(adapter.predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", origin, days,
    ) for days in (30, 60))

    def run(**overrides):
        request = build_request(origin, synthetic_cargo(), Decimal("52"), *forecasts,
                                severe_probability=0.15, laytime_days=4, **overrides)
        result = solve_stochastic(request)
        assert verify_stochastic_milp_result(request, result).verified
        return result

    base = run()
    disrupted = run(severe_wait=9)
    tight = run(delivery_days=25)
    assert base.selected_plan.risk_metrics.expected_demurrage == pytest.approx(1500)
    assert disrupted.objective_value > base.objective_value
    assert base.selected_plan.booking_option.booking_offset_days in (30, 60)
    assert tight.selected_plan.booking_option.booking_offset_days == 0
