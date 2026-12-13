from datetime import date
from pathlib import Path

import pytest

from sprint3.optimization.freight_forecasting.forecast_adapter import (
    FrozenForecastAdapter,
    InsufficientForecastHistoryError,
    StaleForecastDataError,
    UnsupportedForecastError,
)


@pytest.fixture
def adapter():
    return FrozenForecastAdapter()


def test_frozen_model_loads_and_support_matrix_has_exactly_twelve(adapter):
    assert len(adapter.support_matrix) == 12
    assert adapter.model_sha256 == "8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6"


@pytest.mark.parametrize("horizon", [30, 60])
def test_adapter_returns_ordered_positive_historical_forecast(adapter, horizon):
    forecast = adapter.predict_distribution(
        "AUS-HYD-PRD", "Capesize", "coking_coal", date(2025, 9, 1), horizon
    )
    assert forecast.target_date == forecast.as_of_date.fromordinal(
        forecast.as_of_date.toordinal() + horizon
    )
    assert 0 < forecast.q10_calibrated <= forecast.q50 <= forecast.q90_calibrated
    assert forecast.rate_unit == "USD/DMT"
    assert forecast.latest_observation_date <= forecast.as_of_date


def test_capesize_haldia_is_explicitly_rejected(adapter):
    with pytest.raises(UnsupportedForecastError, match="Capesize Haldia"):
        adapter.predict_distribution(
            "AUS-HYD-HLD", "Capesize", "thermal_coal", date(2025, 9, 1), 30
        )


@pytest.mark.parametrize(
    ("route", "vessel", "commodity", "horizon"),
    [
        ("AUS-HYD-HLD", "Capesize", "thermal_coal", 30),
        ("AUS-DHAMRA-PRD", "Panamax", "coking_coal", 30),
        ("AUS-HYD-PRD", "Panamax", "iron_ore", 30),
        ("AUS-HYD-PRD", "Panamax", "coking_coal", 14),
        ("UNKNOWN", "Panamax", "coking_coal", 30),
    ],
)
def test_adapter_rejects_unknown_or_unsupported_requests(
    adapter, route, vessel, commodity, horizon
):
    with pytest.raises(UnsupportedForecastError):
        adapter.predict_distribution(
            route, vessel, commodity, date(2025, 9, 1), horizon
        )


def test_as_of_future_is_stale_not_silently_forecast(adapter):
    with pytest.raises(StaleForecastDataError, match="beyond"):
        adapter.predict_distribution(
            "AUS-HYD-PRD", "Capesize", "coking_coal", date(2027, 1, 1), 30
        )
