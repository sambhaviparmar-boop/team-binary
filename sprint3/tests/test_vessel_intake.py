from datetime import date

import pytest

from sprint3.optimization.cargo_request.schemas import (
    DataStatus,
    MissingRequiredDataError,
    Provenance,
    VesselSpec,
    WeightBasis,
)
from sprint3.optimization.physical_feasibility.vessel_intake import (
    assess_cargo_at_draft,
    available_cargo_capacity,
    convert_quantity_basis,
    estimate_loaded_draft,
    maximum_cargo_intake,
)


def vessel(**overrides):
    values = {
        "vessel_id": "test-panamax",
        "vessel_class": "Panamax",
        "dwt_tonnes": 70000,
        "usable_cargo_capacity_tonnes": 60000,
        "loa_m": 220,
        "beam_m": 32,
        "light_draft_m": 7,
        "laden_draft_m": 14,
        "speed_knots": 12,
        "provenance": Provenance(
            "synthetic intake test",
            DataStatus.ASSUMED,
            effective_from=date(2026, 1, 1),
            effective_to=date(2027, 1, 1),
        ),
        "verification_status": "synthetic_test_only",
        "source_tag": "synthetic",
    }
    values.update(overrides)
    return VesselSpec(**values)


def test_capacity_and_loaded_draft_have_hand_calculated_values():
    ship = vessel()
    assert available_cargo_capacity(ship) == 60000
    assert available_cargo_capacity(ship, cargo_already_loaded_tonnes=10000) == 50000
    assert estimate_loaded_draft(ship, 30000) == 10.5
    assert estimate_loaded_draft(ship, 60000) == 14
    assert estimate_loaded_draft(ship, 0) == 7


def test_maximum_intake_clamps_to_capacity_and_reports_excess():
    ship = vessel()
    half_draft = maximum_cargo_intake(ship, 10.5)
    assert half_draft.physically_feasible
    assert half_draft.maximum_cargo_tonnes == 30000
    full_draft = maximum_cargo_intake(ship, 20)
    assert full_draft.maximum_cargo_tonnes == 60000
    limited = assess_cargo_at_draft(ship, 40000, 10.5)
    assert limited.maximum_cargo_tonnes == 30000
    assert limited.excess_cargo_tonnes == 10000
    assert limited.loaded_draft_m == 11.666666666666666


def test_draft_below_light_draft_is_infeasible_not_zero_cargo_feasible():
    result = maximum_cargo_intake(vessel(), 6.9)
    assert not result.physically_feasible
    assert result.maximum_cargo_tonnes == 0
    assert result.excess_cargo_tonnes is None
    assert "below" in result.reason
    assert not maximum_cargo_intake(vessel(), 0).physically_feasible


def test_invalid_draft_inputs_and_capacity_extrapolation_fail():
    for draft in (-1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            maximum_cargo_intake(vessel(), draft)
    with pytest.raises(ValueError, match="exceeds usable capacity"):
        estimate_loaded_draft(vessel(), 60001)
    with pytest.raises(ValueError):
        estimate_loaded_draft(vessel(), -1)
    zero_cargo = assess_cargo_at_draft(vessel(), 0, 10)
    assert zero_cargo.excess_cargo_tonnes == 0


def test_missing_capacity_is_not_substituted():
    with pytest.raises(MissingRequiredDataError) as error:
        available_cargo_capacity(vessel(usable_cargo_capacity_tonnes=None))
    assert error.value.missing_fields == ("usable_cargo_capacity_tonnes",)


def test_wet_dry_conversion_requires_valid_measured_moisture():
    assert convert_quantity_basis(
        1000, from_basis=WeightBasis.WMT, to_basis=WeightBasis.DMT, moisture_percent=10
    ) == 900
    assert convert_quantity_basis(
        900, from_basis=WeightBasis.DMT, to_basis=WeightBasis.WMT, moisture_percent=10
    ) == 1000
    with pytest.raises(MissingRequiredDataError):
        convert_quantity_basis(
            1000, from_basis=WeightBasis.WMT, to_basis=WeightBasis.DMT, moisture_percent=None
        )
    for moisture in (-1, 100, float("nan")):
        with pytest.raises(ValueError):
            convert_quantity_basis(
                1000,
                from_basis=WeightBasis.WMT,
                to_basis=WeightBasis.DMT,
                moisture_percent=moisture,
            )
    with pytest.raises(ValueError):
        convert_quantity_basis(
            -1, from_basis=WeightBasis.WMT, to_basis=WeightBasis.DMT, moisture_percent=10
        )
