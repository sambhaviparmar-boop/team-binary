from datetime import date

import pytest

from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter


EXPECTED_TUPLES = frozenset({
    ("AUS-HYD-HLD", "Handymax", "thermal_coal"),
    ("AUS-HYD-HLD", "Supramax", "thermal_coal"),
    ("AUS-HYD-PRD", "Capesize", "coking_coal"),
    ("AUS-HYD-PRD", "Capesize", "thermal_coal"),
    ("AUS-HYD-PRD", "Panamax", "coking_coal"),
    ("AUS-HYD-PRD", "Panamax", "thermal_coal"),
    ("AUS-HYD-PRD", "Supramax", "thermal_coal"),
    ("AUS-HYD-VIZ", "Capesize", "coking_coal"),
    ("AUS-HYD-VIZ", "Capesize", "thermal_coal"),
    ("AUS-HYD-VIZ", "Panamax", "coking_coal"),
    ("AUS-HYD-VIZ", "Panamax", "thermal_coal"),
    ("AUS-HYD-VIZ", "Supramax", "thermal_coal"),
})


def test_actual_support_matrix_matches_verified_observation_data():
    adapter = FrozenForecastAdapter()
    assert adapter.support_matrix == EXPECTED_TUPLES


@pytest.mark.parametrize("horizon", [30, 60])
def test_all_twelve_scenarios_produce_valid_forecasts(horizon):
    adapter = FrozenForecastAdapter()
    for route, vessel, commodity in sorted(EXPECTED_TUPLES):
        forecast = adapter.predict_distribution(
            route, vessel, commodity, date(2025, 9, 1), horizon
        )
        assert 0 < forecast.q10_calibrated <= forecast.q50 <= forecast.q90_calibrated
        assert forecast.target_date == forecast.as_of_date.fromordinal(
            forecast.as_of_date.toordinal() + horizon
        )
