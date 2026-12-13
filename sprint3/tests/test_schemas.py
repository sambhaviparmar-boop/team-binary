from datetime import date, datetime

import pytest

from sprint3.optimization.cargo_request.schemas import (
    BerthSpec,
    CargoRequest,
    CongestionScenario,
    CostParameters,
    DataStatus,
    HandlingMode,
    PortConstraint,
    Provenance,
    TideWindow,
    TransferOption,
    ValidationMode,
    VesselSpec,
    WeightBasis,
    MissingRequiredDataError,
)


def provenance(status=DataStatus.ASSUMED):
    return Provenance(
        "synthetic schema test",
        status,
        effective_from=date(2026, 1, 1),
        effective_to=date(2027, 1, 1),
    )


def test_cargo_request_validates_positive_quantity_basis_and_moisture():
    request = CargoRequest("cargo-1", 100.0, "coking_coal", "WMT", 8.5)
    assert request.quantity_tonnes == 100
    assert request.weight_basis is WeightBasis.WMT
    assert request.moisture_percent == 8.5

    for quantity in (0, -1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            CargoRequest("cargo-1", quantity, "coking_coal", WeightBasis.DMT)
    for moisture in (-0.1, 100, float("nan")):
        with pytest.raises(ValueError):
            CargoRequest("cargo-1", 100, "coking_coal", WeightBasis.WMT, moisture)
    with pytest.raises(ValueError, match="WMT or DMT"):
        CargoRequest("cargo-1", 100, "coal", "tonnes")


def test_vessel_rejects_contradictory_physical_dimensions_but_can_represent_gaps():
    with pytest.raises(ValueError, match="laden_draft_m"):
        VesselSpec(
            "v1", "Panamax", 70000, 60000, 220, 32, 14, 14, 12,
            provenance(), "synthetic_test_only", "synthetic",
        )
    with pytest.raises(ValueError, match="capacity"):
        VesselSpec(
            "v1", "Panamax", 70000, 71000, 220, 32, 7, 14, 12,
            provenance(), "synthetic_test_only", "synthetic",
        )
    incomplete = VesselSpec(
        "partial", "Handymax", None, None, None, None, None, None, None,
        provenance(), "missing_source", "missing",
    )
    assert incomplete.usable_cargo_capacity_tonnes is None
    with pytest.raises(MissingRequiredDataError):
        incomplete.require_physical_inputs()


def test_berth_port_and_tide_models_preserve_missing_inputs_and_reject_bad_dates():
    missing_berth = PortConstraint(
        "p1", "Port", None, None, provenance(), "synthetic_test_only",
        "synthetic", requires_tide_window=None,
    )
    assert missing_berth.max_draft_m is None
    with pytest.raises(ValueError, match="effective_to"):
        Provenance(
            "source",
            DataStatus.ASSUMED,
            effective_from=date(2027, 1, 2),
            effective_to=date(2027, 1, 1),
        )

    berth = BerthSpec(
        "b1", "Berth", 200, 30, frozenset({"coal"}), "mechanized",
        provenance(), "synthetic_test_only", "synthetic",
    )
    assert berth.allowed_commodities == frozenset({"coal"})
    berth.require_physical_inputs(berth_type_required=True)
    with pytest.raises(MissingRequiredDataError):
        PortConstraint(
            "p1",
            "Port",
            None,
            None,
            provenance(),
            "synthetic_test_only",
            "synthetic",
            requires_tide_window=None,
        ).require_physical_inputs()
    with pytest.raises(ValueError, match="later"):
        TideWindow(
            "tw1", "p1", datetime(2026, 1, 2), datetime(2026, 1, 1),
            "neap", 7.0, "datum", provenance(), "synthetic_test_only", "synthetic",
        )


def test_transfer_cost_congestion_and_modes_validate_units_and_ranges():
    transfer = TransferOption(
        "lighter", HandlingMode.LIGHTERAGE, 1000, 500, 2, 1,
        provenance(), "synthetic_test_only", "synthetic",
    )
    assert transfer.mode is HandlingMode.LIGHTERAGE
    with pytest.raises(ValueError, match="cannot use direct"):
        TransferOption(
            "direct", HandlingMode.DIRECT, 1000, 500, 0, 0,
            provenance(), "synthetic_test_only", "synthetic",
        )
    with pytest.raises(ValueError, match="currency"):
        CostParameters(
            "demurrage", 1, "US", "US/day",
            provenance(), "synthetic_test_only", "synthetic",
        )
    scenario = CongestionScenario(
        "stress", "p1", 5, 0.15,
        provenance(), "synthetic_test_only", "synthetic",
    )
    assert scenario.probability_weight == 0.15
    with pytest.raises(ValueError, match="probability_weight"):
        CongestionScenario(
            "bad", "p1", 5, 1.1,
            provenance(), "synthetic_test_only", "synthetic",
        )
    assert ValidationMode("development") is ValidationMode.DEVELOPMENT
