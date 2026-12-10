from datetime import date

import pytest

from optimization.cost_calculator import (
    calculate_forecast_freight_cost,
    calculate_forecast_informed_cost_scenarios,
)
from optimization.forecast_adapter import FrozenForecastAdapter
from optimization.schemas import CostBreakdown
from tests.sprint3.deterministic_fixtures import (
    prepare_one_plan,
    synthetic_cargo,
)


def test_wmt_cargo_multiplies_q50_by_correct_dmt_quantity():
    adapter = FrozenForecastAdapter()
    forecast = adapter.predict_distribution(
        "AUS-HYD-PRD", "Capesize", "coking_coal", date(2025, 9, 1), 30
    )
    cargo = synthetic_cargo(10_000)
    freight = calculate_forecast_freight_cost(cargo, forecast, "q50")
    assert freight == pytest.approx(9000 * float(forecast.q50))


def test_missing_moisture_blocks_wmt_conversion():
    adapter = FrozenForecastAdapter()
    forecast = adapter.predict_distribution(
        "AUS-HYD-PRD", "Capesize", "coking_coal", date(2025, 9, 1), 30
    )
    cargo = synthetic_cargo(10_000)
    from optimization.schemas import CargoRequest, WeightBasis

    no_moisture = CargoRequest(
        "no-moisture",
        10_000,
        "coking_coal",
        WeightBasis.WMT,
        None,
    )
    with pytest.raises(ValueError):
        calculate_forecast_freight_cost(no_moisture, forecast, "q50")
