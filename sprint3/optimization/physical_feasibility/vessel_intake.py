"""Vessel capacity and linear draft-intake approximation.

The draft relation is a simplified planning approximation from Action Plan
§6.4, not a certified hydrostatic calculation.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from decimal import Decimal
from numbers import Real

from sprint3.optimization.cargo_request.schemas import (
    MissingRequiredDataError,
    VesselSpec,
    WeightBasis,
)


@dataclass(frozen=True)
class IntakeEstimate:
    physically_feasible: bool
    allowable_draft_m: float
    maximum_cargo_tonnes: float
    excess_cargo_tonnes: float | None
    loaded_draft_m: float | None
    reason: str | None = None


def _finite_nonnegative(value: float, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
        raise ValueError(f"{field_name} must be a finite nonnegative number.")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{field_name} must be a finite nonnegative number.")
    return number


def _require_vessel_fields(vessel: VesselSpec, fields: tuple[str, ...]) -> None:
    missing = tuple(
        name for name in fields if getattr(vessel, name) is None
    )
    if missing:
        raise MissingRequiredDataError(missing)


def available_cargo_capacity(
    vessel: VesselSpec,
    *,
    cargo_already_loaded_tonnes: float = 0.0,
) -> float:
    """Return remaining usable cargo capacity in loaded (wet) tonnes."""
    _require_vessel_fields(vessel, ("usable_cargo_capacity_tonnes",))
    already_loaded = _finite_nonnegative(
        cargo_already_loaded_tonnes, "cargo_already_loaded_tonnes"
    )
    capacity = vessel.usable_cargo_capacity_tonnes
    if already_loaded > capacity:
        raise ValueError("Already-loaded cargo exceeds usable vessel capacity.")
    return capacity - already_loaded


def estimate_loaded_draft(vessel: VesselSpec, cargo_wmt: float) -> float:
    """Estimate draft from loaded wet tonnes; reject capacity extrapolation."""
    _require_vessel_fields(
        vessel,
        ("usable_cargo_capacity_tonnes", "light_draft_m", "laden_draft_m"),
    )
    quantity = _finite_nonnegative(cargo_wmt, "cargo_wmt")
    capacity = vessel.usable_cargo_capacity_tonnes
    if quantity > capacity:
        raise ValueError("Cargo exceeds usable capacity; draft extrapolation is invalid.")
    fraction_loaded = quantity / capacity
    return vessel.light_draft_m + fraction_loaded * (
        vessel.laden_draft_m - vessel.light_draft_m
    )


def maximum_cargo_intake(
    vessel: VesselSpec,
    allowable_draft_m: float,
) -> IntakeEstimate:
    """Calculate maximum loaded cargo under a draft limit, clipped to capacity."""
    _require_vessel_fields(
        vessel,
        ("usable_cargo_capacity_tonnes", "light_draft_m", "laden_draft_m"),
    )
    allowed = _finite_nonnegative(allowable_draft_m, "allowable_draft_m")
    light = vessel.light_draft_m
    laden = vessel.laden_draft_m
    capacity = vessel.usable_cargo_capacity_tonnes
    if laden <= light:
        raise ValueError("laden_draft_m must exceed light_draft_m.")
    if allowed < light:
        return IntakeEstimate(
            physically_feasible=False,
            allowable_draft_m=allowed,
            maximum_cargo_tonnes=0.0,
            excess_cargo_tonnes=None,
            loaded_draft_m=None,
            reason="Allowable draft is below the vessel light draft.",
        )
    intake = capacity * (allowed - light) / (laden - light)
    intake = min(capacity, max(0.0, intake))
    return IntakeEstimate(
        physically_feasible=True,
        allowable_draft_m=allowed,
        maximum_cargo_tonnes=intake,
        excess_cargo_tonnes=None,
        loaded_draft_m=light + (intake / capacity) * (laden - light),
    )


def assess_cargo_at_draft(
    vessel: VesselSpec,
    cargo_wmt: float,
    allowable_draft_m: float,
) -> IntakeEstimate:
    """Return maximum intake and any cargo shortfall at a draft restriction."""
    quantity = _finite_nonnegative(cargo_wmt, "cargo_wmt")
    intake = maximum_cargo_intake(vessel, allowable_draft_m)
    if not intake.physically_feasible:
        return intake
    loaded_draft = (
        estimate_loaded_draft(vessel, quantity)
        if quantity <= vessel.usable_cargo_capacity_tonnes
        else None
    )
    return IntakeEstimate(
        physically_feasible=True,
        allowable_draft_m=intake.allowable_draft_m,
        maximum_cargo_tonnes=intake.maximum_cargo_tonnes,
        excess_cargo_tonnes=max(0.0, quantity - intake.maximum_cargo_tonnes),
        loaded_draft_m=loaded_draft,
    )


def convert_quantity_basis(
    quantity: float,
    *,
    from_basis: WeightBasis,
    to_basis: WeightBasis,
    moisture_percent: float | None,
) -> float:
    """Convert wet/dry metric tonnes only when measured moisture is supplied."""
    amount = _finite_nonnegative(quantity, "quantity")
    try:
        source_basis = WeightBasis(from_basis)
        target_basis = WeightBasis(to_basis)
    except ValueError as error:
        raise ValueError("Weight basis must be WMT or DMT.") from error
    if source_basis is target_basis:
        return amount
    if moisture_percent is None:
        raise MissingRequiredDataError(("moisture_percent",))
    moisture = _finite_nonnegative(moisture_percent, "moisture_percent")
    if moisture >= 100:
        raise ValueError("moisture_percent must be below 100.")
    dry_fraction = 1 - moisture / 100
    if source_basis is WeightBasis.WMT:
        return amount * dry_fraction
    return amount / dry_fraction


def require_fields(
    record: Mapping[str, object],
    required_fields: Sequence[str],
) -> Mapping[str, object]:
    """Return a record only when all named values are present and nonblank."""
    missing = tuple(
        field
        for field in required_fields
        if field not in record
        or record[field] is None
        or (isinstance(record[field], str) and not record[field].strip())
    )
    if missing:
        raise MissingRequiredDataError(missing)
    return record
