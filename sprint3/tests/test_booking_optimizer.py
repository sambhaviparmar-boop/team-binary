from datetime import date
from decimal import Decimal

import pytest

from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
from sprint3.optimization.cargo_request.schemas import BookingAlternative, BookingOption, MissingRequiredDataError
from sprint3.optimization.cargo_request.schemas import propagate_booking_schedule


def test_booking_now_requires_spot_and_future_requires_supported_forecast():
    adapter = FrozenForecastAdapter()
    forecast = adapter.predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 30
    )
    now = BookingOption(
        "now", 0, BookingAlternative.NOW, spot_freight_rate=Decimal("100"),
    )
    assert now.spot_freight_rate == Decimal("100")
    future = BookingOption(
        "future30", 30, BookingAlternative.AFTER_30_DAYS, forecast=forecast,
    )
    assert future.forecast is forecast
    with pytest.raises(MissingRequiredDataError):
        BookingOption("missing-spot", 0, BookingAlternative.NOW)


def test_booking_offset_propagates_schedule_and_future_booking_requires_matching_horizon():
    adapter = FrozenForecastAdapter()
    forecast = adapter.predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 30
    )
    option = BookingOption(
        "future30",
        30,
        BookingAlternative.AFTER_30_DAYS,
        forecast=forecast,
        contractual_laycan_start=date(2025, 10, 1),
        contractual_laycan_end=date(2025, 11, 1),
        final_delivery_deadline=date(2025, 12, 31),
    )
    propagated = propagate_booking_schedule(
        option,
        decision_origin=date(2025, 9, 1),
        vessel_ready_offset_days=5,
        sailing_offset_days=2,
        loading_duration_days=3,
        estimated_sailing_duration_days=20,
    )
    assert propagated.booking_date == date(2025, 10, 1)
    assert propagated.vessel_available_date == date(2025, 10, 6)
    assert propagated.loading_window_start == date(2025, 10, 8)
    assert propagated.loading_window_end == date(2025, 10, 11)


def test_future_delivery_deadline_rejects_delayed_booking():
    adapter = FrozenForecastAdapter()
    forecast = adapter.predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 60
    )
    option = BookingOption(
        "future60",
        60,
        BookingAlternative.AFTER_60_DAYS,
        forecast=forecast,
        final_delivery_deadline=date(2025, 10, 1),
    )
    with pytest.raises(ValueError, match="delivery deadline"):
        propagate_booking_schedule(
            option,
            decision_origin=date(2025, 9, 1),
            estimated_sailing_duration_days=40,
        )
