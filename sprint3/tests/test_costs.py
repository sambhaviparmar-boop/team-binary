"""Direct, forecast-linked, and stochastic scenario cost regression checks."""

from datetime import date

import pytest

from sprint3.optimization.cost_and_uncertainty.cost_calculator import (
    MissingCostDataError,
    calculate_direct_cost_breakdown,
    calculate_forecast_freight_cost,
    calculate_forecast_informed_cost_scenarios,
    calculate_scenario_demurrage,
)
from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
from sprint3.optimization.cargo_request.schemas import CandidateCostInput, CostBreakdown, CostParameters, WeightBasis
from sprint3.tests.deterministic_fixtures import (
    expected_synthetic_cost,
    prepare_one_plan,
    synthetic_cargo,
    synthetic_cost_input,
)


def test_wmt_cargo_is_converted_to_dmt_for_freight_with_hand_calculated_cost():
    cargo = synthetic_cargo(10_000, moisture=10)
    schedule = synthetic_cost_input()

    breakdown = calculate_direct_cost_breakdown(cargo, schedule)

    assert breakdown.dry_quantity_tonnes == 9_000
    assert breakdown.wet_quantity_tonnes == 10_000
    assert breakdown.total_amount == pytest.approx(918_540)
    assert breakdown.total_amount == pytest.approx(
        expected_synthetic_cost(cargo, schedule)
    )
    assert next(line for line in breakdown.lines if line.cost_code == "freight").amount == 900_000


def test_dmt_cargo_without_moisture_can_use_dmt_only_charges():
    cargo = synthetic_cargo(2_000, basis=WeightBasis.DMT, moisture=None)
    schedule = synthetic_cost_input(handling_basis=WeightBasis.DMT)

    breakdown = calculate_direct_cost_breakdown(cargo, schedule)

    assert breakdown.dry_quantity_tonnes == 2_000
    assert breakdown.wet_quantity_tonnes is None


def test_missing_moisture_blocks_wmt_to_dmt_conversion():
    cargo = synthetic_cargo(2_000, moisture=None)
    with pytest.raises(ValueError, match="moisture_percent"):
        calculate_direct_cost_breakdown(cargo, synthetic_cost_input())


def test_missing_required_charge_is_not_treated_as_zero():
    full = synthetic_cost_input()
    incomplete = CandidateCostInput(
        charges=full.charges[:-1],
        waiting_days=full.waiting_days,
        demurrage_days=full.demurrage_days,
        additional_quantities={},
    )

    with pytest.raises(MissingCostDataError, match="demurrage"):
        calculate_direct_cost_breakdown(synthetic_cargo(), incomplete)


def test_explicit_zero_rate_is_a_valid_charge():
    schedule = synthetic_cost_input(
        freight_rate=0,
        port_charge=0,
        handling_rate=0,
        waiting_rate=0,
        demurrage_rate=0,
        waiting_days=0,
        demurrage_days=0,
    )

    assert calculate_direct_cost_breakdown(synthetic_cargo(), schedule).total_amount == 0


def test_included_bunker_is_explained_but_not_double_counted():
    cargo = synthetic_cargo()
    schedule = synthetic_cost_input(
        bunker_rate=4_000,
        bunker_included=True,
    )

    breakdown = calculate_direct_cost_breakdown(cargo, schedule)
    bunker_line = next(line for line in breakdown.lines if line.cost_code == "bunker")

    assert bunker_line.included_in_freight is True
    assert bunker_line.amount == 0
    assert breakdown.total_amount == pytest.approx(
        expected_synthetic_cost(cargo, schedule)
    )


def test_unincluded_bunker_is_added_to_direct_cost():
    schedule = synthetic_cost_input(
        bunker_rate=4_000,
        bunker_included=False,
    )

    breakdown = calculate_direct_cost_breakdown(synthetic_cargo(), schedule)

    assert breakdown.total_amount == pytest.approx(
        expected_synthetic_cost(synthetic_cargo(), schedule)
    )


def test_handling_can_be_charged_on_wmt_only_with_measured_moisture():
    cargo = synthetic_cargo(1000, moisture=20)
    schedule = synthetic_cost_input(handling_basis=WeightBasis.WMT)

    breakdown = calculate_direct_cost_breakdown(cargo, schedule)
    line = next(item for item in breakdown.lines if item.cost_code == "handling")

    assert line.quantity == 1000
    assert line.quantity_unit == "WMT"


def test_bunker_inclusion_flag_is_mandatory_at_schema_boundary():
    with pytest.raises(ValueError, match="bunker must explicitly state"):
        CostParameters(
            "bunker",
            1,
            "USD",
            "USD/voyage",
            synthetic_cost_input().charges[0].provenance,
            "synthetic_test_only",
            "synthetic",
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
    from sprint3.optimization.cargo_request.schemas import CargoRequest, WeightBasis

    no_moisture = CargoRequest(
        "no-moisture",
        10_000,
        "coking_coal",
        WeightBasis.WMT,
        None,
    )
    with pytest.raises(ValueError):
        calculate_forecast_freight_cost(no_moisture, forecast, "q50")


def test_demurrage_scenario_is_calculated_at_scenario_time():
    assert calculate_scenario_demurrage(8, 10, 20) == (0.0, 0.0)
    assert calculate_scenario_demurrage(12, 10, 20) == (2.0, 40.0)
    with pytest.raises(ValueError):
        calculate_scenario_demurrage(12, -1, 20)
