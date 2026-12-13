"""Shared data contracts for Sprint 3."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
import math
from numbers import Real
from pathlib import Path
from typing import Mapping, Protocol, runtime_checkable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class DataStatus(str, Enum):
    VERIFIED = "verified"
    RESEARCH_STAGE = "research_stage"
    CALIBRATED = "calibrated"
    ASSUMED = "assumed"
    TEMPLATE_ONLY = "template_only"


class ValidationMode(str, Enum):
    DEVELOPMENT = "development"
    OPERATIONAL = "operational"


class WeightBasis(str, Enum):
    WMT = "WMT"
    DMT = "DMT"


class HandlingMode(str, Enum):
    DIRECT = "direct"
    LIGHTERAGE = "lighterage"
    TRANSSHIPMENT = "transshipment"


class DraftLimitKind(str, Enum):
    ALLOWABLE_DRAFT = "allowable_draft"
    TIDE_HEIGHT = "tide_height"
    CHANNEL_DEPTH = "channel_depth"


class FeasibilityStatus(str, Enum):
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    UNSUPPORTED = "UNSUPPORTED"


class SolverStatus(str, Enum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    NOT_SOLVED = "NOT_SOLVED"
    SOLVER_UNAVAILABLE = "SOLVER_UNAVAILABLE"
    INVALID_INPUT = "INVALID_INPUT"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    UNSUPPORTED = "UNSUPPORTED"


class DataClassification(str, Enum):
    SYNTHETIC = "synthetic"
    OPERATIONAL = "operational"
    RESEARCH = "research"


class OptimizationStatus(str, Enum):
    OPTIMAL = "optimal"
    FEASIBLE_LIMIT = "feasible_limit"
    INFEASIBLE = "infeasible"
    UNSUPPORTED = "unsupported"
    BLOCKED_DATA = "blocked_data"
    INVALID_REQUEST = "invalid_request"
    SOLVER_UNAVAILABLE = "solver_unavailable"


class ConfigurationError(ValueError):
    """Raised when a Sprint 3 configuration is invalid or not usable."""


class MissingRequiredDataError(ValueError):
    """Raised when mandatory input fields are absent or blank."""

    def __init__(self, missing_fields: tuple[str, ...]) -> None:
        self.missing_fields = missing_fields
        super().__init__(f"Missing required data fields: {', '.join(missing_fields)}")


@dataclass(frozen=True)
class ConfigurationDocument:
    schema_version: int
    data_status: DataStatus
    records: tuple[Mapping[str, object], ...]
    path: Path


@dataclass(frozen=True)
class Provenance:
    source_reference: str
    data_status: DataStatus
    source_id: int | None = None
    effective_from: date | None = None
    effective_to: date | None = None

    def __post_init__(self) -> None:
        _nonblank(self.source_reference, "source_reference")
        if not isinstance(self.data_status, DataStatus):
            try:
                object.__setattr__(self, "data_status", DataStatus(self.data_status))
            except (TypeError, ValueError) as error:
                raise ValueError("Unknown provenance data_status.") from error
        if self.source_id is not None and (
            isinstance(self.source_id, bool)
            or not isinstance(self.source_id, int)
            or self.source_id < 1
        ):
            raise ValueError("source_id must be a positive integer when supplied.")
        for field_name in ("effective_from", "effective_to"):
            value = getattr(self, field_name)
            if value is not None and (
                not isinstance(value, date) or isinstance(value, datetime)
            ):
                raise ValueError(f"{field_name} must be a date.")
        if (
            self.effective_from is not None
            and self.effective_to is not None
            and self.effective_to < self.effective_from
        ):
            raise ValueError("effective_to must not precede effective_from.")


def _finite_number(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
        raise ValueError(f"{field_name} must be a finite number.")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be a finite number.")
    return number


def _optional_positive(value: float | None, field_name: str) -> float | None:
    if value is None:
        return None
    number = _finite_number(value, field_name)
    if number <= 0:
        raise ValueError(f"{field_name} must be positive.")
    return number


def _optional_nonnegative(value: float | None, field_name: str) -> float | None:
    if value is None:
        return None
    number = _finite_number(value, field_name)
    if number < 0:
        raise ValueError(f"{field_name} must not be negative.")
    return number


def _nonblank(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} is required.")


def _normalize_set(
    values: frozenset[str] | None,
    field_name: str,
) -> frozenset[str] | None:
    if values is None:
        return None
    if not isinstance(values, (set, frozenset, tuple, list)):
        raise ValueError(f"{field_name} must be a collection of strings.")
    result = frozenset(values)
    if any(not isinstance(value, str) or not value.strip() for value in result):
        raise ValueError(f"{field_name} must contain nonblank strings.")
    return result


def validate_scenario_probability_set(
    set_name: str,
    scenario_probabilities: tuple[tuple[str, float], ...],
    *,
    tolerance: float = 1e-9,
) -> None:
    """Validate an applicable discrete probability set."""
    if not scenario_probabilities:
        raise ValueError(f"{set_name} scenario probability set is missing.")
    ids: list[str] = []
    total = 0.0
    for scenario_id, weight in scenario_probabilities:
        _nonblank(scenario_id, f"{set_name} scenario_id")
        if scenario_id in ids:
            raise ValueError(f"Duplicate {set_name} scenario identifier: {scenario_id}")
        ids.append(scenario_id)
        number = _finite_number(weight, f"{set_name} probability_weight")
        if number < 0 or number > 1:
            raise ValueError(f"{set_name} probability weight must be in [0, 1].")
        total += number
    if not math.isclose(total, 1.0, rel_tol=0.0, abs_tol=tolerance):
        raise ValueError(f"{set_name} scenario probabilities must sum to exactly one.")


def _validate_zoned_datetime(value: datetime, time_zone: str, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be a timezone-aware datetime.")
    try:
        zone = ZoneInfo(time_zone)
    except (TypeError, ValueError, ZoneInfoNotFoundError) as error:
        raise ValueError(f"time_zone must be a valid IANA timezone: {time_zone!r}.") from error
    if value.astimezone(zone).utcoffset() != value.utcoffset():
        raise ValueError(f"{field_name} offset does not match {time_zone}.")


@dataclass(frozen=True)
class CargoRequest:
    request_id: str
    quantity_tonnes: float
    commodity: str
    weight_basis: WeightBasis
    moisture_percent: float | None = None
    required_berth_type: str | None = None

    def __post_init__(self) -> None:
        _nonblank(self.request_id, "request_id")
        _nonblank(self.commodity, "commodity")
        quantity = _finite_number(self.quantity_tonnes, "quantity_tonnes")
        if quantity <= 0:
            raise ValueError("quantity_tonnes must be positive.")
        object.__setattr__(self, "quantity_tonnes", quantity)
        if not isinstance(self.weight_basis, WeightBasis):
            try:
                object.__setattr__(self, "weight_basis", WeightBasis(self.weight_basis))
            except (TypeError, ValueError) as error:
                raise ValueError("weight_basis must be WMT or DMT.") from error
        if self.moisture_percent is not None:
            moisture = _finite_number(self.moisture_percent, "moisture_percent")
            if not 0 <= moisture < 100:
                raise ValueError("moisture_percent must be in [0, 100).")
            object.__setattr__(self, "moisture_percent", moisture)
        if self.required_berth_type is not None:
            _nonblank(self.required_berth_type, "required_berth_type")


@dataclass(frozen=True)
class VesselSpec:
    vessel_id: str
    vessel_class: str
    dwt_tonnes: float | None
    usable_cargo_capacity_tonnes: float | None
    loa_m: float | None
    beam_m: float | None
    light_draft_m: float | None
    laden_draft_m: float | None
    speed_knots: float | None
    provenance: Provenance
    verification_status: str
    source_tag: str
    dwt_min_tonnes: float | None = None
    dwt_max_tonnes: float | None = None
    laden_draft_min_m: float | None = None
    laden_draft_max_m: float | None = None

    def __post_init__(self) -> None:
        _nonblank(self.vessel_id, "vessel_id")
        _nonblank(self.vessel_class, "vessel_class")
        _nonblank(self.verification_status, "verification_status")
        _nonblank(self.source_tag, "source_tag")
        for field_name in (
            "dwt_tonnes",
            "usable_cargo_capacity_tonnes",
            "loa_m",
            "beam_m",
            "light_draft_m",
            "laden_draft_m",
            "speed_knots",
            "dwt_min_tonnes",
            "dwt_max_tonnes",
            "laden_draft_min_m",
            "laden_draft_max_m",
        ):
            value = _optional_positive(getattr(self, field_name), field_name)
            object.__setattr__(self, field_name, value)
        if (
            self.light_draft_m is not None
            and self.laden_draft_m is not None
            and self.laden_draft_m <= self.light_draft_m
        ):
            raise ValueError("laden_draft_m must exceed light_draft_m.")
        if (
            self.dwt_min_tonnes is not None
            and self.dwt_max_tonnes is not None
            and self.dwt_min_tonnes > self.dwt_max_tonnes
        ):
            raise ValueError("dwt_min_tonnes must not exceed dwt_max_tonnes.")
        if (
            self.laden_draft_min_m is not None
            and self.laden_draft_max_m is not None
            and self.laden_draft_min_m > self.laden_draft_max_m
        ):
            raise ValueError("laden draft range minimum must not exceed maximum.")
        if (
            self.dwt_tonnes is not None
            and self.usable_cargo_capacity_tonnes is not None
            and self.usable_cargo_capacity_tonnes > self.dwt_tonnes
        ):
            raise ValueError("Usable cargo capacity cannot exceed vessel DWT.")

    def require_physical_inputs(self) -> None:
        missing = tuple(
            name
            for name in (
                "dwt_tonnes",
                "usable_cargo_capacity_tonnes",
                "loa_m",
                "beam_m",
                "light_draft_m",
                "laden_draft_m",
                "speed_knots",
            )
            if getattr(self, name) is None
        )
        if missing:
            raise MissingRequiredDataError(missing)


@dataclass(frozen=True)
class BerthSpec:
    berth_id: str
    berth_name: str
    max_loa_m: float | None
    max_beam_m: float | None
    allowed_commodities: frozenset[str] | None
    berth_type: str | None
    provenance: Provenance
    verification_status: str
    source_tag: str
    allowed_vessel_classes: frozenset[str] | None = None
    design_draft_m: float | None = None
    present_depth_m: float | None = None
    reference_draft_m: float | None = None
    design_max_dwt_tonnes: float | None = None

    def __post_init__(self) -> None:
        for field_name in ("berth_id", "berth_name", "verification_status", "source_tag"):
            _nonblank(getattr(self, field_name), field_name)
        if self.berth_type is not None:
            _nonblank(self.berth_type, "berth_type")
        for field_name in (
            "max_loa_m",
            "max_beam_m",
            "design_draft_m",
            "present_depth_m",
            "reference_draft_m",
            "design_max_dwt_tonnes",
        ):
            object.__setattr__(
                self, field_name, _optional_positive(getattr(self, field_name), field_name)
            )
        object.__setattr__(
            self, "allowed_commodities", _normalize_set(self.allowed_commodities, "allowed_commodities")
        )
        object.__setattr__(
            self,
            "allowed_vessel_classes",
            _normalize_set(self.allowed_vessel_classes, "allowed_vessel_classes"),
        )

    def require_physical_inputs(self, *, berth_type_required: bool = False) -> None:
        missing = tuple(
            name
            for name, value in (
                ("max_loa_m", self.max_loa_m),
                ("max_beam_m", self.max_beam_m),
                ("allowed_commodities", self.allowed_commodities),
                ("berth_type", self.berth_type if berth_type_required else True),
            )
            if value is None
        )
        if missing:
            raise MissingRequiredDataError(missing)


@dataclass(frozen=True)
class PortConstraint:
    port_id: str
    port_name: str
    max_draft_m: float | None
    berth: BerthSpec | None
    provenance: Provenance
    verification_status: str
    source_tag: str
    max_dwt_tonnes: float | None = None
    requires_tide_window: bool | None = None

    def __post_init__(self) -> None:
        _nonblank(self.port_id, "port_id")
        _nonblank(self.port_name, "port_name")
        _nonblank(self.verification_status, "verification_status")
        _nonblank(self.source_tag, "source_tag")
        object.__setattr__(self, "max_draft_m", _optional_positive(self.max_draft_m, "max_draft_m"))
        object.__setattr__(
            self, "max_dwt_tonnes", _optional_positive(self.max_dwt_tonnes, "max_dwt_tonnes")
        )
        if self.requires_tide_window is not None and not isinstance(
            self.requires_tide_window, bool
        ):
            raise ValueError("requires_tide_window must be true, false, or missing.")

    def require_physical_inputs(self) -> None:
        missing = []
        if self.requires_tide_window is None:
            missing.append("requires_tide_window")
        if self.max_draft_m is None and self.requires_tide_window is not True:
            missing.append("max_draft_m")
        if self.berth is None:
            missing.append("berth")
        if missing:
            raise MissingRequiredDataError(tuple(missing))


@dataclass(frozen=True)
class TideWindow:
    window_id: str
    port_id: str
    starts_at: datetime
    ends_at: datetime
    tide_type: str
    allowable_draft_m: float | None
    datum: str
    provenance: Provenance
    verification_status: str
    source_tag: str
    berth_id: str | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "window_id",
            "port_id",
            "tide_type",
            "datum",
            "verification_status",
            "source_tag",
        ):
            _nonblank(getattr(self, field_name), field_name)
        if not isinstance(self.starts_at, datetime) or not isinstance(
            self.ends_at, datetime
        ):
            raise ValueError("Tide window boundaries must be datetimes.")
        try:
            valid_order = self.ends_at > self.starts_at
        except TypeError as error:
            raise ValueError("Tide window boundaries must use compatible time zones.") from error
        if not valid_order:
            raise ValueError("Tide window ends_at must be later than starts_at.")
        if self.berth_id is not None:
            _nonblank(self.berth_id, "berth_id")
        object.__setattr__(
            self,
            "allowable_draft_m",
            _optional_positive(self.allowable_draft_m, "allowable_draft_m"),
        )


@dataclass(frozen=True)
class TransferOption:
    option_id: str
    mode: HandlingMode
    capacity_tonnes: float | None
    throughput_tonnes_per_day: float | None
    loss_percent: float | None
    delay_days: float | None
    provenance: Provenance
    verification_status: str
    source_tag: str

    def __post_init__(self) -> None:
        _nonblank(self.option_id, "option_id")
        _nonblank(self.verification_status, "verification_status")
        _nonblank(self.source_tag, "source_tag")
        if not isinstance(self.mode, HandlingMode):
            try:
                object.__setattr__(self, "mode", HandlingMode(self.mode))
            except (TypeError, ValueError) as error:
                raise ValueError("mode must be a supported handling mode.") from error
        if self.mode is HandlingMode.DIRECT:
            raise ValueError("TransferOption cannot use direct handling mode.")
        for field_name in ("capacity_tonnes", "throughput_tonnes_per_day"):
            object.__setattr__(
                self, field_name, _optional_positive(getattr(self, field_name), field_name)
            )
        for field_name in ("loss_percent", "delay_days"):
            object.__setattr__(
                self, field_name, _optional_nonnegative(getattr(self, field_name), field_name)
            )
        if self.loss_percent is not None and self.loss_percent >= 100:
            raise ValueError("loss_percent must be below 100.")


@dataclass(frozen=True)
class CostParameters:
    cost_code: str
    amount: float
    currency: str
    unit_basis: str
    provenance: Provenance
    verification_status: str
    source_tag: str
    quantity_basis: WeightBasis | None = None
    included_in_freight: bool | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "cost_code",
            "currency",
            "unit_basis",
            "verification_status",
            "source_tag",
        ):
            _nonblank(getattr(self, field_name), field_name)
        amount = _finite_number(self.amount, "amount")
        if amount < 0:
            raise ValueError("amount must not be negative.")
        object.__setattr__(self, "amount", amount)
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter currency code.")
        if not isinstance(self.unit_basis, str) or "/" not in self.unit_basis:
            raise ValueError("unit_basis must specify a rate such as USD/DMT or USD/day.")
        rate_currency, denominator = self.unit_basis.split("/", maxsplit=1)
        if rate_currency != self.currency:
            raise ValueError("unit_basis currency must match currency.")
        if denominator not in {"DMT", "WMT", "tonne", "day", "call", "voyage"}:
            raise ValueError("Unsupported cost unit basis.")
        if self.quantity_basis is not None:
            try:
                object.__setattr__(
                    self, "quantity_basis", WeightBasis(self.quantity_basis)
                )
            except (TypeError, ValueError) as error:
                raise ValueError("quantity_basis must be WMT or DMT.") from error
        if denominator == "tonne" and self.quantity_basis is None:
            raise ValueError("USD/tonne requires an explicit WMT or DMT quantity_basis.")
        if denominator == "DMT" and self.quantity_basis not in (None, WeightBasis.DMT):
            raise ValueError("USD/DMT cannot be paired with a non-DMT quantity_basis.")
        if denominator == "WMT" and self.quantity_basis not in (None, WeightBasis.WMT):
            raise ValueError("USD/WMT cannot be paired with a non-WMT quantity_basis.")
        if self.included_in_freight is not None and not isinstance(
            self.included_in_freight, bool
        ):
            raise ValueError("included_in_freight must be true, false, or missing.")
        if self.cost_code in {"bunker", "vessel_hire"} and self.included_in_freight is None:
            raise ValueError(
                f"{self.cost_code} must explicitly state whether freight already includes it."
            )
        if (
            self.included_in_freight
            and self.cost_code not in {"bunker", "vessel_hire", "other"}
        ):
            raise ValueError("Only bunker, vessel_hire or other may be included in freight.")


@dataclass(frozen=True)
class CongestionScenario:
    scenario_id: str
    port_id: str
    wait_days: float
    probability_weight: float | None
    provenance: Provenance
    verification_status: str
    source_tag: str
    berth_id: str | None = None
    applicable_from: date | None = None
    applicable_to: date | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "scenario_id",
            "port_id",
            "verification_status",
            "source_tag",
        ):
            _nonblank(getattr(self, field_name), field_name)
        wait_days = _finite_number(self.wait_days, "wait_days")
        if wait_days < 0:
            raise ValueError("wait_days must not be negative.")
        object.__setattr__(self, "wait_days", wait_days)
        if self.probability_weight is not None:
            weight = _finite_number(self.probability_weight, "probability_weight")
            if not 0 <= weight <= 1:
                raise ValueError("probability_weight must be in [0, 1].")
            object.__setattr__(self, "probability_weight", weight)
        if self.berth_id is not None:
            _nonblank(self.berth_id, "berth_id")
        for field_name in ("applicable_from", "applicable_to"):
            value = getattr(self, field_name)
            if value is not None and (
                not isinstance(value, date) or isinstance(value, datetime)
            ):
                raise ValueError(f"{field_name} must be a date.")
        if (
            self.applicable_from is not None
            and self.applicable_to is not None
            and self.applicable_to < self.applicable_from
        ):
            raise ValueError("applicable_to must not precede applicable_from.")


@dataclass(frozen=True)
class OptimizationInput:
    cargo: CargoRequest
    candidate_vessels: tuple[VesselSpec, ...]
    candidate_ports: tuple[PortConstraint, ...]
    evaluation_date: date
    validation_mode: ValidationMode
    tide_windows: tuple[TideWindow, ...] = ()
    transfer_options: tuple[TransferOption, ...] = ()
    cost_parameters: tuple[CostParameters, ...] = ()
    congestion_scenarios: tuple[CongestionScenario, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.evaluation_date, date):
            raise ValueError("evaluation_date is required.")
        if isinstance(self.evaluation_date, datetime):
            raise ValueError("evaluation_date must be a date, not a datetime.")
        if not isinstance(self.validation_mode, ValidationMode):
            try:
                object.__setattr__(
                    self, "validation_mode", ValidationMode(self.validation_mode)
                )
            except (TypeError, ValueError) as error:
                raise ValueError("validation_mode must be development or operational.") from error
        for field_name in (
            "candidate_vessels",
            "candidate_ports",
            "tide_windows",
            "transfer_options",
            "cost_parameters",
            "congestion_scenarios",
        ):
            object.__setattr__(self, field_name, tuple(getattr(self, field_name)))


@dataclass(frozen=True)
class ConstraintDetail:
    constraint_name: str
    status: FeasibilityStatus
    actual_value: object | None
    allowed_value: object | None
    unit: str | None
    margin: float | None
    rejection_reason: str | None
    data_provenance: str | None


@dataclass(frozen=True)
class FeasibilityResult:
    vessel_id: str
    port_id: str
    berth_id: str | None
    tide_window_id: str | None
    handling_mode: HandlingMode
    status: FeasibilityStatus
    constraints: tuple[ConstraintDetail, ...]

    @property
    def rejection_reasons(self) -> tuple[str, ...]:
        return tuple(
            detail.rejection_reason
            for detail in self.constraints
            if detail.rejection_reason is not None
        )


@dataclass(frozen=True)
class CostLine:
    cost_code: str
    quantity: float
    quantity_unit: str
    unit_rate: float
    rate_unit: str
    amount: float
    currency: str
    provenance: Provenance
    source_tag: str
    included_in_freight: bool = False
    scope_id: str | None = None
    verification_status: str = "unknown"

    def __post_init__(self) -> None:
        for field_name in ("cost_code", "quantity_unit", "rate_unit", "source_tag"):
            _nonblank(getattr(self, field_name), field_name)
        for field_name in ("quantity", "unit_rate", "amount"):
            value = _finite_number(getattr(self, field_name), field_name)
            if value < 0:
                raise ValueError(f"{field_name} must not be negative.")
            object.__setattr__(self, field_name, value)
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter currency code.")
        if not isinstance(self.included_in_freight, bool):
            raise ValueError("included_in_freight must be a boolean.")
        if self.scope_id is not None:
            _nonblank(self.scope_id, "scope_id")
        _nonblank(self.verification_status, "verification_status")


@dataclass(frozen=True)
class CostBreakdown:
    lines: tuple[CostLine, ...]
    total_amount: float
    currency: str
    original_quantity_tonnes: float
    original_quantity_basis: WeightBasis
    wet_quantity_tonnes: float | None
    dry_quantity_tonnes: float
    moisture_percent: float | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "lines", tuple(self.lines))
        for field_name in (
            "total_amount",
            "original_quantity_tonnes",
            "dry_quantity_tonnes",
        ):
            value = _finite_number(getattr(self, field_name), field_name)
            if value < 0:
                raise ValueError(f"{field_name} must not be negative.")
            object.__setattr__(self, field_name, value)
        if self.original_quantity_tonnes <= 0 or self.dry_quantity_tonnes <= 0:
            raise ValueError("Original and dry cargo quantities must be positive.")
        if self.wet_quantity_tonnes is not None:
            wet = _finite_number(self.wet_quantity_tonnes, "wet_quantity_tonnes")
            if wet <= 0:
                raise ValueError("wet_quantity_tonnes must be positive when supplied.")
            object.__setattr__(self, "wet_quantity_tonnes", wet)
        if self.moisture_percent is not None:
            moisture = _finite_number(self.moisture_percent, "moisture_percent")
            if not 0 <= moisture < 100:
                raise ValueError("moisture_percent must be in [0, 100).")
            object.__setattr__(self, "moisture_percent", moisture)
        if not isinstance(self.original_quantity_basis, WeightBasis):
            object.__setattr__(
                self, "original_quantity_basis", WeightBasis(self.original_quantity_basis)
            )
        if any(not isinstance(line, CostLine) for line in self.lines):
            raise ValueError("lines must contain CostLine records.")
        if any(line.currency != self.currency for line in self.lines):
            raise ValueError("Every cost line must use the breakdown currency.")
        if self.original_quantity_basis is WeightBasis.WMT:
            if self.moisture_percent is None or self.wet_quantity_tonnes is None:
                raise ValueError("WMT breakdown requires moisture and wet quantity.")
            expected_dry = self.original_quantity_tonnes * (
                1 - self.moisture_percent / 100
            )
            if not math.isclose(
                self.wet_quantity_tonnes,
                self.original_quantity_tonnes,
                rel_tol=1e-10,
                abs_tol=1e-8,
            ) or not math.isclose(
                self.dry_quantity_tonnes,
                expected_dry,
                rel_tol=1e-10,
                abs_tol=1e-8,
            ):
                raise ValueError("WMT/DMT quantities do not match moisture conversion.")
        elif not math.isclose(
            self.dry_quantity_tonnes,
            self.original_quantity_tonnes,
            rel_tol=1e-10,
            abs_tol=1e-8,
        ):
            raise ValueError("DMT breakdown dry quantity must equal original quantity.")
        line_total = sum(line.amount for line in self.lines)
        if not math.isclose(self.total_amount, line_total, rel_tol=1e-10, abs_tol=1e-8):
            raise ValueError("Cost breakdown total must equal the sum of its lines.")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter currency code.")


@dataclass(frozen=True)
class ArrivalWindow:
    earliest_arrival_at: datetime
    latest_arrival_at: datetime
    time_zone: str

    def __post_init__(self) -> None:
        _nonblank(self.time_zone, "time_zone")
        _validate_zoned_datetime(
            self.earliest_arrival_at, self.time_zone, "earliest_arrival_at"
        )
        _validate_zoned_datetime(
            self.latest_arrival_at, self.time_zone, "latest_arrival_at"
        )
        if self.latest_arrival_at < self.earliest_arrival_at:
            raise ValueError("latest_arrival_at must not precede earliest_arrival_at.")


@dataclass(frozen=True)
class TideSlotCandidate:
    slot_id: str
    window: TideWindow
    time_zone: str
    draft_limit_kind: DraftLimitKind | None
    under_keel_clearance_included: bool | None
    transit_duration_hours: float | None
    handling_duration_hours: float | None
    source_depth_m: float | None = None
    required_ukc_m: float | None = None

    def __post_init__(self) -> None:
        _nonblank(self.slot_id, "slot_id")
        _nonblank(self.time_zone, "time_zone")
        _validate_zoned_datetime(self.window.starts_at, self.time_zone, "window.starts_at")
        _validate_zoned_datetime(self.window.ends_at, self.time_zone, "window.ends_at")
        if self.draft_limit_kind is not None and not isinstance(
            self.draft_limit_kind, DraftLimitKind
        ):
            try:
                object.__setattr__(
                    self, "draft_limit_kind", DraftLimitKind(self.draft_limit_kind)
                )
            except (TypeError, ValueError) as error:
                raise ValueError("draft_limit_kind is not supported.") from error
        if self.under_keel_clearance_included is not None and not isinstance(
            self.under_keel_clearance_included, bool
        ):
            raise ValueError("under_keel_clearance_included must be true, false, or missing.")
        object.__setattr__(
            self,
            "transit_duration_hours",
            _optional_positive(self.transit_duration_hours, "transit_duration_hours"),
        )
        object.__setattr__(
            self,
            "handling_duration_hours",
            _optional_nonnegative(self.handling_duration_hours, "handling_duration_hours"),
        )
        for field_name in ("source_depth_m", "required_ukc_m"):
            object.__setattr__(
                self, field_name, _optional_positive(getattr(self, field_name), field_name)
            )
        if self.draft_limit_kind is DraftLimitKind.CHANNEL_DEPTH and (
            self.source_depth_m is None or self.required_ukc_m is None
        ):
            raise ValueError(
                "Channel depth requires an explicit source depth and required UKC."
            )
        if self.under_keel_clearance_included is True and self.required_ukc_m is not None:
            raise ValueError(
                "Do not subtract a separate UKC when the source limit includes UKC."
            )

    def effective_allowable_draft_m(self) -> float | None:
        if self.draft_limit_kind is DraftLimitKind.ALLOWABLE_DRAFT:
            if self.under_keel_clearance_included is not True:
                return None
            return self.window.allowable_draft_m
        if self.draft_limit_kind is DraftLimitKind.CHANNEL_DEPTH:
            if self.source_depth_m is None or self.required_ukc_m is None:
                return None
            result = self.source_depth_m - self.required_ukc_m
            return result if result > 0 else None
        return None


@dataclass(frozen=True)
class WaitingDecision:
    option_id: str
    vessel_id: str
    port_id: str
    berth_id: str | None
    tide_slot: TideSlotCandidate
    arrival_window: ArrivalWindow
    estimated_arrival_at: datetime
    delivery_deadline: datetime
    entry_at: datetime | None
    transit_complete_at: datetime | None
    delivery_at: datetime | None
    waiting_hours: float | None
    laytime_hours: float | None
    counted_hours_before_waiting: float | None
    waiting_counts_toward_laytime: bool | None
    waiting_rate: CostParameters | None
    demurrage_rate: CostParameters | None
    feasibility_status: FeasibilityStatus
    cost_breakdown: CostBreakdown | None
    cost_error: str | None
    rejection_reasons: tuple[str, ...]
    provenance: tuple[Provenance, ...]

    def __post_init__(self) -> None:
        for field_name in ("option_id", "vessel_id", "port_id"):
            _nonblank(getattr(self, field_name), field_name)
        if self.arrival_window.time_zone != self.tide_slot.time_zone:
            raise ValueError("arrival_window and tide_slot must use the same IANA timezone.")
        _validate_zoned_datetime(
            self.estimated_arrival_at,
            self.tide_slot.time_zone,
            "estimated_arrival_at",
        )
        _validate_zoned_datetime(
            self.delivery_deadline,
            self.tide_slot.time_zone,
            "delivery_deadline",
        )
        if not isinstance(self.feasibility_status, FeasibilityStatus):
            object.__setattr__(
                self,
                "feasibility_status",
                FeasibilityStatus(self.feasibility_status),
            )
        if self.feasibility_status is not FeasibilityStatus.INFEASIBLE and not (
            self.arrival_window.earliest_arrival_at
            <= self.estimated_arrival_at
            <= self.arrival_window.latest_arrival_at
        ):
            raise ValueError("A non-infeasible arrival must lie within arrival_window.")
        if self.waiting_hours is not None:
            hours = _finite_number(self.waiting_hours, "waiting_hours")
            if hours < 0:
                raise ValueError("waiting_hours must not be negative.")
            object.__setattr__(self, "waiting_hours", hours)
        for field_name in ("laytime_hours", "counted_hours_before_waiting"):
            value = getattr(self, field_name)
            if value is not None:
                number = _finite_number(value, field_name)
                if number < 0:
                    raise ValueError(f"{field_name} must not be negative.")
                object.__setattr__(self, field_name, number)


class BaselinePolicy(str, Enum):
    B0_NAIVE_SPOT = "B0_naive_spot"
    B1_RULE_OF_THUMB = "B1_rule_of_thumb"
    FREIGHTIQ = "FreightIQ"


@dataclass(frozen=True)
class BaselineDecision:
    policy: BaselinePolicy
    cargo_request_id: str
    decision_origin: date
    vessel_class: str | None
    port_id: str | None
    berth_id: str | None
    transportation_mode: HandlingMode
    booking_offset_days: int
    feasible: bool
    expected_cost: float | None
    realized_cost: float | None
    cost_currency: str
    cost_breakdown: Mapping[str, float]
    deadline_compliant: bool
    provenance: tuple[Provenance, ...]
    data_classification: DataClassification
    rejection_reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.policy, BaselinePolicy):
            object.__setattr__(self, "policy", BaselinePolicy(self.policy))
        _nonblank(self.cargo_request_id, "cargo_request_id")
        if not isinstance(self.decision_origin, date) or isinstance(self.decision_origin, datetime):
            raise ValueError("decision_origin must be a date.")
        if not isinstance(self.transportation_mode, HandlingMode):
            object.__setattr__(self, "transportation_mode", HandlingMode(self.transportation_mode))
        if isinstance(self.booking_offset_days, bool) or not isinstance(self.booking_offset_days, int) or self.booking_offset_days < 0:
            raise ValueError("booking_offset_days must be nonnegative.")
        if not isinstance(self.feasible, bool) or not isinstance(self.deadline_compliant, bool):
            raise ValueError("feasibility and deadline_compliance must be booleans.")
        for name in ("expected_cost", "realized_cost"):
            value = getattr(self, name)
            if value is not None:
                number = _finite_number(value, name)
                if number < 0:
                    raise ValueError(f"{name} must not be negative.")
                object.__setattr__(self, name, number)
        _nonblank(self.cost_currency, "cost_currency")
        object.__setattr__(self, "cost_breakdown", dict(self.cost_breakdown))
        object.__setattr__(self, "provenance", tuple(self.provenance))
        object.__setattr__(self, "rejection_reasons", tuple(self.rejection_reasons))
        if not isinstance(self.data_classification, DataClassification):
            object.__setattr__(self, "data_classification", DataClassification(self.data_classification))


@dataclass(frozen=True)
class ReplayObservation:
    observation_id: str
    decision_origin: date
    evaluation_date: date
    freight_rate: float | None
    realized_cost: float | None
    cost_currency: str
    provenance_reference: str
    data_classification: DataClassification

    def __post_init__(self) -> None:
        _nonblank(self.observation_id, "observation_id")
        _nonblank(self.provenance_reference, "provenance_reference")
        _nonblank(self.cost_currency, "cost_currency")
        for name in ("freight_rate", "realized_cost"):
            value = getattr(self, name)
            if value is not None:
                number = _finite_number(value, name)
                if number < 0:
                    raise ValueError(f"{name} must not be negative.")
                object.__setattr__(self, name, number)


@dataclass(frozen=True)
class ComparisonRequest:
    cargo_request_id: str
    decision_origin: date
    cargo: CargoRequest
    validation_mode: ValidationMode
    freightiq_decision: BaselineDecision
    baseline_decisions: tuple[BaselineDecision, ...]
    currency: str
    data_classification: DataClassification

    def __post_init__(self) -> None:
        _nonblank(self.cargo_request_id, "cargo_request_id")
        object.__setattr__(self, "baseline_decisions", tuple(self.baseline_decisions))


@dataclass(frozen=True)
class BaselineComparisonResult:
    request: ComparisonRequest
    comparable_case_count: int
    excluded_case_count: int
    absolute_savings: float | None
    percentage_savings: float | None
    aggregate_cost_weighted_savings: float | None
    freightiq_decision: BaselineDecision
    baseline_decision: BaselineDecision
    independent_verification: bool
    exclusion_reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("comparable_case_count", "excluded_case_count"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be nonnegative.")


@dataclass(frozen=True)
class SensitivityParameter:
    parameter_id: str
    original_value: float
    modified_value: float
    unit: str
    classification: DataClassification

    def __post_init__(self) -> None:
        _nonblank(self.parameter_id, "parameter_id")
        _nonblank(self.unit, "unit")
        for name in ("original_value", "modified_value"):
            number = _finite_number(getattr(self, name), name)
            if number < 0:
                raise ValueError(f"{name} must not be negative.")
            object.__setattr__(self, name, number)


@dataclass(frozen=True)
class SensitivityResult:
    parameter: SensitivityParameter
    selected_vessel: str | None
    selected_port: str | None
    transportation_mode: HandlingMode
    booking_offset_days: int
    expected_total_cost: float | None
    cost_difference: float | None
    physically_feasible: bool
    optimal_decision_changed: bool
    rejection_reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.transportation_mode, HandlingMode):
            object.__setattr__(self, "transportation_mode", HandlingMode(self.transportation_mode))
        object.__setattr__(self, "rejection_reasons", tuple(self.rejection_reasons))
        if self.waiting_counts_toward_laytime is not None and not isinstance(
            self.waiting_counts_toward_laytime, bool
        ):
            raise ValueError("waiting_counts_toward_laytime must be true, false, or missing.")
        if self.entry_at is not None:
            _validate_zoned_datetime(self.entry_at, self.tide_slot.time_zone, "entry_at")
        if self.transit_complete_at is not None:
            _validate_zoned_datetime(
                self.transit_complete_at, self.tide_slot.time_zone, "transit_complete_at"
            )
        if self.delivery_at is not None:
            _validate_zoned_datetime(self.delivery_at, self.tide_slot.time_zone, "delivery_at")
        object.__setattr__(self, "rejection_reasons", tuple(self.rejection_reasons))
        object.__setattr__(self, "provenance", tuple(self.provenance))


@dataclass(frozen=True)
class TransferService:
    service_id: str
    mode: HandlingMode
    location_id: str
    origin_port_id: str
    destination_port_id: str
    capacity_tonnes: float | None
    throughput_tonnes_per_day: float | None
    loss_percent: float | None
    delay_hours: float | None
    available: bool | None
    allowed_commodities: frozenset[str] | None
    cost_parameters: tuple[CostParameters, ...]
    provenance: Provenance
    verification_status: str
    source_tag: str
    intermediate_port_id: str | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "service_id",
            "location_id",
            "origin_port_id",
            "destination_port_id",
            "verification_status",
            "source_tag",
        ):
            _nonblank(getattr(self, field_name), field_name)
        if not isinstance(self.mode, HandlingMode):
            try:
                object.__setattr__(self, "mode", HandlingMode(self.mode))
            except (TypeError, ValueError) as error:
                raise ValueError("mode must be a supported handling mode.") from error
        if self.mode is HandlingMode.DIRECT:
            raise ValueError("A transfer service cannot have direct mode.")
        if self.mode is HandlingMode.TRANSSHIPMENT and self.intermediate_port_id is None:
            raise ValueError("A transshipment service requires an intermediate_port_id.")
        if self.intermediate_port_id is not None:
            _nonblank(self.intermediate_port_id, "intermediate_port_id")
        object.__setattr__(
            self, "capacity_tonnes", _optional_positive(self.capacity_tonnes, "capacity_tonnes")
        )
        object.__setattr__(
            self,
            "throughput_tonnes_per_day",
            _optional_positive(self.throughput_tonnes_per_day, "throughput_tonnes_per_day"),
        )
        object.__setattr__(
            self, "delay_hours", _optional_nonnegative(self.delay_hours, "delay_hours")
        )
        if self.loss_percent is not None:
            loss = _finite_number(self.loss_percent, "loss_percent")
            if not 0 <= loss < 100:
                raise ValueError("loss_percent must be in [0, 100).")
            object.__setattr__(self, "loss_percent", loss)
        if self.available is not None and not isinstance(self.available, bool):
            raise ValueError("available must be true, false, or missing.")
        object.__setattr__(
            self, "allowed_commodities", _normalize_set(self.allowed_commodities, "allowed_commodities")
        )
        object.__setattr__(self, "cost_parameters", tuple(self.cost_parameters))


@dataclass(frozen=True)
class CargoAllocation:
    request_id: str
    weight_basis: WeightBasis
    requested_quantity_tonnes: float
    retained_quantity_tonnes: float
    transferred_quantity_tonnes: float
    delivered_quantity_tonnes: float
    loss_quantity_tonnes: float = 0.0

    def __post_init__(self) -> None:
        _nonblank(self.request_id, "request_id")
        if not isinstance(self.weight_basis, WeightBasis):
            object.__setattr__(self, "weight_basis", WeightBasis(self.weight_basis))
        for field_name in (
            "requested_quantity_tonnes",
            "retained_quantity_tonnes",
            "transferred_quantity_tonnes",
            "delivered_quantity_tonnes",
            "loss_quantity_tonnes",
        ):
            number = _finite_number(getattr(self, field_name), field_name)
            if number < 0:
                raise ValueError(f"{field_name} must not be negative.")
            object.__setattr__(self, field_name, number)
        if self.requested_quantity_tonnes <= 0:
            raise ValueError("requested_quantity_tonnes must be positive.")
        if not math.isclose(
            self.requested_quantity_tonnes,
            self.retained_quantity_tonnes + self.transferred_quantity_tonnes,
            rel_tol=1e-10,
            abs_tol=1e-7,
        ):
            raise ValueError("Loaded cargo must equal retained plus transferred cargo.")
        if not math.isclose(
            self.requested_quantity_tonnes,
            self.delivered_quantity_tonnes + self.loss_quantity_tonnes,
            rel_tol=1e-10,
            abs_tol=1e-7,
        ):
            raise ValueError("Cargo must equal delivered quantity plus explicitly recorded loss.")


@dataclass(frozen=True)
class ShippingLeg:
    leg_id: str
    origin: PortConstraint
    destination: PortConstraint
    vessel: VesselSpec
    cargo_quantity_tonnes: float
    weight_basis: WeightBasis
    departure_at: datetime
    arrival_at: datetime
    time_zone: str
    loading_duration_hours: float
    unloading_duration_hours: float
    cost_parameters: tuple[CostParameters, ...]
    cost_quantities: Mapping[str, float] | None = None
    origin_tide_slot: TideSlotCandidate | None = None
    destination_tide_slot: TideSlotCandidate | None = None

    def __post_init__(self) -> None:
        _nonblank(self.leg_id, "leg_id")
        _nonblank(self.time_zone, "time_zone")
        quantity = _finite_number(self.cargo_quantity_tonnes, "cargo_quantity_tonnes")
        if quantity <= 0:
            raise ValueError("cargo_quantity_tonnes must be positive.")
        object.__setattr__(self, "cargo_quantity_tonnes", quantity)
        if not isinstance(self.weight_basis, WeightBasis):
            object.__setattr__(self, "weight_basis", WeightBasis(self.weight_basis))
        _validate_zoned_datetime(self.departure_at, self.time_zone, "departure_at")
        _validate_zoned_datetime(self.arrival_at, self.time_zone, "arrival_at")
        if self.arrival_at <= self.departure_at:
            raise ValueError("Leg arrival_at must follow departure_at.")
        for field_name in ("loading_duration_hours", "unloading_duration_hours"):
            number = _finite_number(getattr(self, field_name), field_name)
            if number < 0:
                raise ValueError(f"{field_name} must not be negative.")
            object.__setattr__(self, field_name, number)
        object.__setattr__(self, "cost_parameters", tuple(self.cost_parameters))
        if self.cost_quantities is not None:
            quantities: dict[str, float] = {}
            for name, value in self.cost_quantities.items():
                _nonblank(name, "cost_quantities key")
                quantity = _finite_number(value, f"cost_quantities.{name}")
                if quantity < 0:
                    raise ValueError(f"cost_quantities.{name} must not be negative.")
                quantities[name] = quantity
            object.__setattr__(self, "cost_quantities", quantities)
        if self.origin.port_id == self.destination.port_id:
            raise ValueError("A shipping leg must have distinct origin and destination ports.")


@dataclass(frozen=True)
class LighterageDecision:
    service_id: str
    mother_vessel_id: str
    onward_leg_id: str
    loaded_quantity_wmt: float
    retained_quantity_wmt: float
    lightered_quantity_wmt: float
    delivered_quantity_wmt: float
    allowable_draft_m: float
    post_lighterage_draft_m: float | None
    transfer_duration_hours: float
    feasibility_status: FeasibilityStatus
    cost_breakdown: CostBreakdown | None
    cost_error: str | None
    rejection_reasons: tuple[str, ...]
    provenance: tuple[Provenance, ...]
    loss_quantity_wmt: float = 0.0

    def __post_init__(self) -> None:
        for field_name in ("service_id", "mother_vessel_id", "onward_leg_id"):
            _nonblank(getattr(self, field_name), field_name)
        for field_name in (
            "loaded_quantity_wmt",
            "retained_quantity_wmt",
            "lightered_quantity_wmt",
            "delivered_quantity_wmt",
            "allowable_draft_m",
            "transfer_duration_hours",
            "loss_quantity_wmt",
        ):
            number = _finite_number(getattr(self, field_name), field_name)
            if number < 0 or (
                field_name == "allowable_draft_m" and number == 0
            ):
                raise ValueError(f"{field_name} is outside its valid range.")
            object.__setattr__(self, field_name, number)
        if self.post_lighterage_draft_m is not None:
            draft = _finite_number(self.post_lighterage_draft_m, "post_lighterage_draft_m")
            if draft <= 0:
                raise ValueError("post_lighterage_draft_m must be positive.")
            object.__setattr__(self, "post_lighterage_draft_m", draft)
        if not math.isclose(
            self.loaded_quantity_wmt,
            self.retained_quantity_wmt + self.lightered_quantity_wmt,
            rel_tol=1e-10,
            abs_tol=1e-7,
        ):
            raise ValueError("Lighterage must conserve loaded cargo.")
        if not math.isclose(
            self.delivered_quantity_wmt + self.loss_quantity_wmt,
            self.loaded_quantity_wmt,
            rel_tol=1e-10,
            abs_tol=1e-7,
        ):
            raise ValueError("Lighterage must account for delivered cargo and explicit losses.")
        object.__setattr__(self, "rejection_reasons", tuple(self.rejection_reasons))
        object.__setattr__(self, "provenance", tuple(self.provenance))


@dataclass(frozen=True)
class TransshipmentDecision:
    service_id: str
    intermediate_port_id: str
    leg_ids: tuple[str, ...]
    cargo_quantity_tonnes: float
    delivered_quantity_tonnes: float
    weight_basis: WeightBasis
    transfer_duration_hours: float
    storage_duration_hours: float
    feasibility_status: FeasibilityStatus
    cost_breakdown: CostBreakdown | None
    cost_error: str | None
    rejection_reasons: tuple[str, ...]
    provenance: tuple[Provenance, ...]
    loss_quantity_tonnes: float = 0.0

    def __post_init__(self) -> None:
        for field_name in ("service_id", "intermediate_port_id"):
            _nonblank(getattr(self, field_name), field_name)
        object.__setattr__(self, "leg_ids", tuple(self.leg_ids))
        if len(self.leg_ids) < 2 or any(not item.strip() for item in self.leg_ids):
            raise ValueError("Transshipment requires at least two identified shipping legs.")
        for field_name in (
            "cargo_quantity_tonnes",
            "delivered_quantity_tonnes",
        ):
            number = _finite_number(getattr(self, field_name), field_name)
            if number <= 0:
                raise ValueError(f"{field_name} must be positive.")
            object.__setattr__(self, field_name, number)
        for field_name in (
            "transfer_duration_hours",
            "storage_duration_hours",
            "loss_quantity_tonnes",
        ):
            number = _finite_number(getattr(self, field_name), field_name)
            if number < 0:
                raise ValueError(f"{field_name} must not be negative.")
            object.__setattr__(self, field_name, number)
        if not math.isclose(
            self.cargo_quantity_tonnes,
            self.delivered_quantity_tonnes + self.loss_quantity_tonnes,
            rel_tol=1e-10,
            abs_tol=1e-7,
        ):
            raise ValueError("Transshipment must account for delivered cargo and explicit losses.")
        if not isinstance(self.weight_basis, WeightBasis):
            object.__setattr__(self, "weight_basis", WeightBasis(self.weight_basis))
        object.__setattr__(self, "rejection_reasons", tuple(self.rejection_reasons))
        object.__setattr__(self, "provenance", tuple(self.provenance))


@dataclass(frozen=True)
class MultiLegTransportationPlan:
    candidate_id: str
    mode: HandlingMode
    cargo: CargoRequest
    legs: tuple[ShippingLeg, ...]
    allocation: CargoAllocation
    cost_breakdown: CostBreakdown | None
    feasibility_status: FeasibilityStatus
    rejection_reasons: tuple[str, ...]
    cost_error: str | None
    classification: DataClassification
    transfer_service: TransferService | None = None
    waiting_decisions: tuple[WaitingDecision, ...] = ()
    lighterage_decision: LighterageDecision | None = None
    transshipment_decision: TransshipmentDecision | None = None

    def __post_init__(self) -> None:
        _nonblank(self.candidate_id, "candidate_id")
        if not isinstance(self.mode, HandlingMode):
            object.__setattr__(self, "mode", HandlingMode(self.mode))
        object.__setattr__(self, "legs", tuple(self.legs))
        if not self.legs:
            raise ValueError("A complete transportation plan must contain a shipping leg.")
        if self.mode is HandlingMode.DIRECT and len(self.legs) != 1:
            raise ValueError("Direct mode supports exactly one explicit shipping leg.")
        if self.mode in {HandlingMode.LIGHTERAGE, HandlingMode.TRANSSHIPMENT} and len(
            self.legs
        ) != 2:
            raise ValueError(
                "Transfer alternatives require exactly two explicit shipping legs; additional legs are unsupported."
            )
        leg_ids = [leg.leg_id for leg in self.legs]
        if len(leg_ids) != len(set(leg_ids)):
            raise ValueError("Shipping leg IDs must be unique within a plan.")
        if self.allocation.request_id != self.cargo.request_id:
            raise ValueError("Cargo allocation request_id must match the cargo request.")
        if self.mode is HandlingMode.LIGHTERAGE and self.lighterage_decision is None:
            raise ValueError("A lighterage plan requires a LighterageDecision.")
        if self.mode is HandlingMode.TRANSSHIPMENT and self.transshipment_decision is None:
            raise ValueError("A transshipment plan requires a TransshipmentDecision.")
        if self.mode is not HandlingMode.DIRECT and self.transfer_service is None:
            raise ValueError("A transfer plan requires an explicit transfer service.")
        if self.mode is HandlingMode.LIGHTERAGE and (
            self.legs[0].origin.port_id != self.legs[1].origin.port_id
            or self.legs[0].destination.port_id != self.legs[1].destination.port_id
        ):
            raise ValueError("Lighterage mother and onward legs must share a source and destination.")
        if self.mode is HandlingMode.LIGHTERAGE and self.transfer_service is not None and (
            self.transfer_service.origin_port_id != self.legs[0].origin.port_id
            or self.transfer_service.destination_port_id != self.legs[0].destination.port_id
        ):
            raise ValueError("Lighterage service route must match both shipping legs.")
        if self.mode is HandlingMode.TRANSSHIPMENT and (
            self.legs[0].destination.port_id != self.legs[1].origin.port_id
        ):
            raise ValueError("Transshipment legs must connect through one intermediate port.")
        if self.mode is HandlingMode.TRANSSHIPMENT and (
            self.transshipment_decision is not None
            and self.transshipment_decision.intermediate_port_id
            != self.legs[0].destination.port_id
        ):
            raise ValueError("Transshipment decision hub must match the shipping-leg connection.")
        if self.mode is HandlingMode.TRANSSHIPMENT and self.transfer_service is not None and (
            self.transfer_service.origin_port_id != self.legs[0].origin.port_id
            or self.transfer_service.destination_port_id != self.legs[1].destination.port_id
            or self.transfer_service.intermediate_port_id
            != self.legs[0].destination.port_id
        ):
            raise ValueError("Transshipment service route must match the two shipping legs.")
        if self.cost_breakdown is not None and self.cost_error is not None:
            raise ValueError("A plan cannot have both a cost breakdown and cost error.")
        if not isinstance(self.feasibility_status, FeasibilityStatus):
            object.__setattr__(
                self, "feasibility_status", FeasibilityStatus(self.feasibility_status)
            )
        if not isinstance(self.classification, DataClassification):
            object.__setattr__(
                self, "classification", DataClassification(self.classification)
            )
        object.__setattr__(self, "rejection_reasons", tuple(self.rejection_reasons))
        object.__setattr__(self, "waiting_decisions", tuple(self.waiting_decisions))

    @property
    def total_cost(self) -> float | None:
        return (
            self.cost_breakdown.total_amount
            if self.cost_breakdown is not None
            else None
        )

    @property
    def provenance(self) -> tuple[Provenance, ...]:
        sources = []
        for leg in self.legs:
            sources.extend(
                (leg.origin.provenance, leg.destination.provenance, leg.vessel.provenance)
            )
            if leg.origin.berth is not None:
                sources.append(leg.origin.berth.provenance)
            if leg.destination.berth is not None:
                sources.append(leg.destination.berth.provenance)
            sources.extend(item.provenance for item in leg.cost_parameters)
            if leg.origin_tide_slot is not None:
                sources.append(leg.origin_tide_slot.window.provenance)
            if leg.destination_tide_slot is not None:
                sources.append(leg.destination_tide_slot.window.provenance)
        if self.transfer_service is not None:
            sources.append(self.transfer_service.provenance)
            sources.extend(
                item.provenance for item in self.transfer_service.cost_parameters
            )
        return tuple(sources)


@dataclass(frozen=True)
class TransportationOptimizationInput:
    cargo: CargoRequest
    candidate_plans: tuple[MultiLegTransportationPlan, ...]
    evaluation_date: date
    validation_mode: ValidationMode
    currency: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "candidate_plans", tuple(self.candidate_plans))
        if not isinstance(self.evaluation_date, date) or isinstance(
            self.evaluation_date, datetime
        ):
            raise ValueError("evaluation_date must be a date.")
        if not isinstance(self.validation_mode, ValidationMode):
            object.__setattr__(
                self, "validation_mode", ValidationMode(self.validation_mode)
            )
        _nonblank(self.currency, "currency")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter code.")
        if any(plan.cargo != self.cargo for plan in self.candidate_plans):
            raise ValueError("Every complete candidate must use the requested cargo.")
        origins = {plan.legs[0].origin.port_id for plan in self.candidate_plans}
        if len(origins) > 1:
            raise ValueError("All alternatives in one optimization input must share an origin port.")


@dataclass(frozen=True)
class TransportationOptimizationResult:
    status: SolverStatus
    solver_name: str
    solver_version: str | None
    objective_value: float | None
    currency: str
    solve_duration_seconds: float
    candidate_count: int
    feasible_candidate_ids: tuple[str, ...]
    rejected_candidates: tuple[MultiLegTransportationPlan, ...]
    selected_plan: MultiLegTransportationPlan | None
    equivalent_optimal_candidate_ids: tuple[str, ...]
    runner_up_candidate_id: str | None
    runner_up_cost: float | None
    variable_count: int
    constraint_count: int
    diagnostics: Mapping[str, object]

    def __post_init__(self) -> None:
        if not isinstance(self.status, SolverStatus):
            object.__setattr__(self, "status", SolverStatus(self.status))
        if self.objective_value is not None:
            value = _finite_number(self.objective_value, "objective_value")
            if value < 0:
                raise ValueError("objective_value must not be negative.")
            object.__setattr__(self, "objective_value", value)
        if not math.isfinite(self.solve_duration_seconds) or self.solve_duration_seconds < 0:
            raise ValueError("solve_duration_seconds must be finite and nonnegative.")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter code.")
        for field_name in ("candidate_count", "variable_count", "constraint_count"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{field_name} must be a nonnegative integer.")
        object.__setattr__(self, "feasible_candidate_ids", tuple(self.feasible_candidate_ids))
        object.__setattr__(self, "rejected_candidates", tuple(self.rejected_candidates))
        object.__setattr__(
            self,
            "equivalent_optimal_candidate_ids",
            tuple(self.equivalent_optimal_candidate_ids),
        )
        if self.status in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE}:
            if self.selected_plan is None or self.objective_value is None:
                raise ValueError("A solved transportation result requires a selected plan.")
            if self.selected_plan.candidate_id not in self.feasible_candidate_ids:
                raise ValueError("Selected plan must be in feasible_candidate_ids.")
        elif self.selected_plan is not None:
            raise ValueError("An unsolved transportation result cannot select a plan.")


@dataclass(frozen=True)
class CandidateCostInput:
    charges: tuple[CostParameters, ...]
    waiting_days: float
    demurrage_days: float
    additional_quantities: Mapping[str, float]

    def __post_init__(self) -> None:
        object.__setattr__(self, "charges", tuple(self.charges))
        for field_name in ("waiting_days", "demurrage_days"):
            number = _finite_number(getattr(self, field_name), field_name)
            if number < 0:
                raise ValueError(f"{field_name} must not be negative.")
            object.__setattr__(self, field_name, number)
        quantities = dict(self.additional_quantities)
        for name, value in quantities.items():
            _nonblank(name, "additional quantity code")
            number = _finite_number(value, f"additional_quantities[{name}]")
            if number < 0:
                raise ValueError("Additional cost quantities must not be negative.")
            quantities[name] = number
        object.__setattr__(self, "additional_quantities", quantities)


@dataclass(frozen=True)
class CandidatePlan:
    candidate_id: str
    cargo: CargoRequest
    vessel: VesselSpec
    port: PortConstraint
    physical_feasibility: FeasibilityResult
    cost_input: CandidateCostInput | None
    cost_breakdown: CostBreakdown | None
    cost_error: str | None
    classification: DataClassification
    tide_window: TideWindow | None = None

    def __post_init__(self) -> None:
        _nonblank(self.candidate_id, "candidate_id")
        if self.physical_feasibility.vessel_id != self.vessel.vessel_id:
            raise ValueError("Candidate feasibility vessel ID does not match VesselSpec.")
        if self.physical_feasibility.port_id != self.port.port_id:
            raise ValueError("Candidate feasibility port ID does not match PortConstraint.")
        berth_id = self.port.berth.berth_id if self.port.berth else None
        if self.physical_feasibility.berth_id != berth_id:
            raise ValueError("Candidate feasibility berth ID does not match PortConstraint.")
        if self.cost_breakdown is not None and self.cost_error is not None:
            raise ValueError("A candidate cannot have both a cost breakdown and cost error.")
        if not isinstance(self.classification, DataClassification):
            object.__setattr__(
                self, "classification", DataClassification(self.classification)
            )

    @property
    def vessel_id(self) -> str:
        return self.vessel.vessel_id

    @property
    def vessel_class(self) -> str:
        return self.vessel.vessel_class

    @property
    def port_id(self) -> str:
        return self.port.port_id

    @property
    def port_name(self) -> str:
        return self.port.port_name

    @property
    def berth_id(self) -> str | None:
        return self.port.berth.berth_id if self.port.berth else None

    @property
    def source_provenance(self) -> tuple[Provenance, ...]:
        sources = [self.vessel.provenance, self.port.provenance]
        if self.port.berth is not None:
            sources.append(self.port.berth.provenance)
        if self.tide_window is not None:
            sources.append(self.tide_window.provenance)
        if self.cost_input is not None:
            sources.extend(charge.provenance for charge in self.cost_input.charges)
        return tuple(sources)


@dataclass(frozen=True)
class DeterministicOptimizationInput:
    cargo: CargoRequest
    candidate_plans: tuple[CandidatePlan, ...]
    evaluation_date: date
    validation_mode: ValidationMode
    currency: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "candidate_plans", tuple(self.candidate_plans))
        if not isinstance(self.evaluation_date, date) or isinstance(
            self.evaluation_date, datetime
        ):
            raise ValueError("evaluation_date must be a date.")
        if not isinstance(self.validation_mode, ValidationMode):
            object.__setattr__(
                self, "validation_mode", ValidationMode(self.validation_mode)
            )
        _nonblank(self.currency, "currency")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter currency code.")
        if any(plan.cargo != self.cargo for plan in self.candidate_plans):
            raise ValueError("Candidate cargo must match deterministic input cargo.")


@dataclass(frozen=True)
class OptimizationDecision:
    candidate_id: str
    vessel_id: str
    vessel_class: str
    port_id: str
    berth_id: str | None
    cargo_quantity_tonnes: float
    cargo_basis: WeightBasis
    total_cost: float
    currency: str
    cost_breakdown: CostBreakdown
    physical_feasibility: FeasibilityResult
    provenance: tuple[Provenance, ...]
    classification: DataClassification

    def __post_init__(self) -> None:
        for field_name in ("candidate_id", "vessel_id", "vessel_class", "port_id", "currency"):
            _nonblank(getattr(self, field_name), field_name)
        quantity = _finite_number(self.cargo_quantity_tonnes, "cargo_quantity_tonnes")
        amount = _finite_number(self.total_cost, "total_cost")
        if quantity <= 0 or amount < 0:
            raise ValueError("Decision cargo must be positive and cost nonnegative.")
        object.__setattr__(self, "cargo_quantity_tonnes", quantity)
        object.__setattr__(self, "total_cost", amount)
        if self.cost_breakdown.currency != self.currency or not math.isclose(
            self.cost_breakdown.total_amount, amount, rel_tol=1e-10, abs_tol=1e-8
        ):
            raise ValueError("Decision cost must match its currency and breakdown.")
        if self.physical_feasibility.status is not FeasibilityStatus.FEASIBLE:
            raise ValueError("A selected decision must be physically feasible.")
        if not isinstance(self.cargo_basis, WeightBasis):
            object.__setattr__(self, "cargo_basis", WeightBasis(self.cargo_basis))
        if not isinstance(self.classification, DataClassification):
            object.__setattr__(
                self, "classification", DataClassification(self.classification)
            )
        object.__setattr__(self, "provenance", tuple(self.provenance))


@dataclass(frozen=True)
class OptimizationResult:
    status: SolverStatus
    solver_name: str
    solver_version: str | None
    objective_value: float | None
    currency: str
    solve_duration_seconds: float
    evaluated_candidates: int
    feasible_candidates: int
    rejected_candidates: tuple[CandidatePlan, ...]
    variable_count: int
    constraint_count: int
    objective_bound: float | None
    optimality_gap: float | None
    selected_plan: OptimizationDecision | None
    feasible_candidate_ids: tuple[str, ...]
    candidate_plans: tuple[CandidatePlan, ...]
    equivalent_optimal_candidate_ids: tuple[str, ...]
    diagnostics: Mapping[str, object]

    def __post_init__(self) -> None:
        if not isinstance(self.status, SolverStatus):
            object.__setattr__(self, "status", SolverStatus(self.status))
        _nonblank(self.solver_name, "solver_name")
        for field_name in (
            "solve_duration_seconds",
            "objective_value",
            "objective_bound",
            "optimality_gap",
        ):
            value = getattr(self, field_name)
            if value is not None:
                number = _finite_number(value, field_name)
                if field_name in {"solve_duration_seconds", "optimality_gap"} and number < 0:
                    raise ValueError(f"{field_name} must not be negative.")
                object.__setattr__(self, field_name, number)
        for field_name in (
            "evaluated_candidates",
            "feasible_candidates",
            "variable_count",
            "constraint_count",
        ):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{field_name} must be a nonnegative integer.")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter currency code.")
        object.__setattr__(self, "feasible_candidate_ids", tuple(self.feasible_candidate_ids))
        object.__setattr__(self, "candidate_plans", tuple(self.candidate_plans))
        object.__setattr__(
            self, "equivalent_optimal_candidate_ids", tuple(self.equivalent_optimal_candidate_ids)
        )
        if self.feasible_candidates != len(self.feasible_candidate_ids):
            raise ValueError("feasible_candidates must match feasible_candidate_ids.")
        if len(set(self.feasible_candidate_ids)) != len(self.feasible_candidate_ids):
            raise ValueError("feasible_candidate_ids must be unique.")
        if len(set(self.equivalent_optimal_candidate_ids)) != len(
            self.equivalent_optimal_candidate_ids
        ):
            raise ValueError("equivalent_optimal_candidate_ids must be unique.")
        if self.status in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE}:
            if self.selected_plan is None or self.objective_value is None:
                raise ValueError("A solved result requires a selected plan and objective.")
            if self.selected_plan.candidate_id not in self.feasible_candidate_ids:
                raise ValueError("Selected candidate must appear in feasible_candidate_ids.")
            if not math.isclose(
                self.selected_plan.total_cost,
                self.objective_value,
                rel_tol=1e-10,
                abs_tol=1e-8,
            ):
                raise ValueError("Selected plan cost must match objective_value.")
        elif self.selected_plan is not None:
            raise ValueError("An unsolved result cannot contain a selected plan.")
        if not set(self.equivalent_optimal_candidate_ids).issubset(
            self.feasible_candidate_ids
        ):
            raise ValueError("Equivalent optimum IDs must be feasible candidate IDs.")


@dataclass(frozen=True)
class ForecastQuantiles:
    q10: Decimal
    q50: Decimal
    q90: Decimal
    rate_unit: str = "USD/DMT"

    def __post_init__(self) -> None:
        values = (self.q10, self.q50, self.q90)
        if self.rate_unit != "USD/DMT":
            raise ValueError("Forecast rates must use the frozen model unit USD/DMT.")
        if any(not value.is_finite() or value <= 0 for value in values):
            raise ValueError("Forecast quantiles must be finite and positive.")
        if not self.q10 <= self.q50 <= self.q90:
            raise ValueError("Forecast quantiles must be ordered q10 <= q50 <= q90.")


@runtime_checkable
class CalibratedForecast(Protocol):
    """Fields used by costing, booking and scenario generation."""

    @property
    def route_id(self) -> str: ...
    @property
    def vessel_class(self) -> str: ...
    @property
    def commodity(self) -> str: ...
    @property
    def as_of_date(self) -> date: ...
    @property
    def target_date(self) -> date: ...
    @property
    def horizon_days(self) -> int: ...
    @property
    def q10_calibrated(self) -> Decimal: ...
    @property
    def q50(self) -> Decimal: ...
    @property
    def q90_calibrated(self) -> Decimal: ...
    @property
    def rate_unit(self) -> str: ...
    @property
    def currency(self) -> str: ...
    @property
    def model_identifier(self) -> str: ...
    @property
    def model_sha256(self) -> str: ...
    @property
    def observation_source(self) -> str: ...


@dataclass(frozen=True)
class ForecastDistribution:
    route_id: str
    vessel_class: str
    commodity: str
    as_of_date: date
    target_date: date
    horizon_days: int
    q10_raw: Decimal
    q50_raw: Decimal
    q90_raw: Decimal
    q10_calibrated: Decimal
    q50: Decimal
    q90_calibrated: Decimal
    rate_unit: str
    currency: str
    model_identifier: str
    model_sha256: str
    calibration_provenance: str
    calibration_sha256: str | None
    observation_source: str
    data_classification: str
    latest_observation_date: date
    validation_status: str
    feature_contract_sha256: str

    def __post_init__(self) -> None:
        for field_name in (
            "route_id",
            "vessel_class",
            "commodity",
            "observation_source",
            "data_classification",
            "validation_status",
            "model_identifier",
        ):
            _nonblank(getattr(self, field_name), field_name)
        if not isinstance(self.as_of_date, date) or isinstance(self.as_of_date, datetime):
            raise ValueError("as_of_date must be a date.")
        if not isinstance(self.target_date, date) or isinstance(self.target_date, datetime):
            raise ValueError("target_date must be a date.")
        if not isinstance(self.latest_observation_date, date) or isinstance(
            self.latest_observation_date, datetime
        ):
            raise ValueError("latest_observation_date must be a date.")
        if isinstance(self.horizon_days, bool) or not isinstance(self.horizon_days, int):
            raise ValueError("horizon_days must be an integer.")
        if self.horizon_days not in {30, 60}:
            raise ValueError("Only 30- and 60-day forecast horizons are supported.")
        if self.target_date != self.as_of_date + timedelta(days=self.horizon_days):
            raise ValueError("target_date must equal as_of_date plus horizon_days.")
        if self.latest_observation_date > self.as_of_date:
            raise ValueError("latest_observation_date cannot follow as_of_date.")
        if self.rate_unit != "USD/DMT":
            raise ValueError("Frozen forecasts must use USD/DMT.")
        if self.currency != "USD":
            raise ValueError("Frozen forecast currency must be USD.")
        if len(self.model_sha256) != 64:
            raise ValueError("model_sha256 must be a SHA-256 digest.")
        if any(char not in "0123456789abcdef" for char in self.model_sha256):
            raise ValueError("model_sha256 must be lowercase hexadecimal.")
        if self.calibration_sha256 is not None:
            if len(self.calibration_sha256) != 64:
                raise ValueError("calibration_sha256 must be a SHA-256 digest.")
            if any(char not in "0123456789abcdef" for char in self.calibration_sha256):
                raise ValueError("calibration_sha256 must be lowercase hexadecimal.")
        if len(self.feature_contract_sha256) != 64:
            raise ValueError("feature_contract_sha256 must be a SHA-256 digest.")
        values = (
            self.q10_raw,
            self.q50_raw,
            self.q90_raw,
            self.q10_calibrated,
            self.q50,
            self.q90_calibrated,
        )
        if any(not isinstance(value, Decimal) or not value.is_finite() or value <= 0 for value in values):
            raise ValueError("Forecast values must be finite, positive Decimals.")
        if not self.q10_calibrated <= self.q50 <= self.q90_calibrated:
            raise ValueError("Calibrated quantiles must be ordered q10 <= q50 <= q90.")
        if self.validation_status not in {"valid", "insufficient_history", "stale"}:
            raise ValueError("Unsupported forecast validation_status.")


@dataclass(frozen=True)
class ForecastCostScenario:
    name: str
    freight_rate_usd_per_dmt: Decimal
    freight_cost_usd: Decimal
    non_freight_cost_usd: Decimal
    total_cost_usd: Decimal


@dataclass(frozen=True)
class ForecastInformedCostBreakdown:
    forecast: CalibratedForecast
    dmt_quantity: float
    scenarios: tuple[ForecastCostScenario, ...]
    selected_scenario_name: str
    cost_breakdown_by_scenario: tuple[CostBreakdown, ...]


@dataclass(frozen=True)
class ConstraintViolation:
    code: str
    message: str
    source_reference: str | None = None


class DependencePolicy(str, Enum):
    INDEPENDENCE = "independence"
    SUPPLIED_JOINT = "supplied_joint"
    UNSPECIFIED = "unspecified"


class ScenarioFeasibilityPolicy(str, Enum):
    HARD_ALL_POSITIVE_PROBABILITY = "hard_all_positive_probability"


class BookingAlternative(str, Enum):
    NOW = "now"
    AFTER_30_DAYS = "after_30_days"
    AFTER_60_DAYS = "after_60_days"


@dataclass(frozen=True)
class ScenarioProbability:
    scenario_id: str
    probability_weight: float

    def __post_init__(self) -> None:
        _nonblank(self.scenario_id, "scenario_id")
        weight = _finite_number(self.probability_weight, "probability_weight")
        if weight < 0 or weight > 1:
            raise ValueError("probability_weight must be in [0, 1].")
        object.__setattr__(self, "probability_weight", weight)


@dataclass(frozen=True)
class FreightScenario:
    scenario_id: str
    quantile_id: str
    freight_rate: Decimal
    probability_weight: float
    forecast: CalibratedForecast | None = None
    currency: str = "USD"
    rate_unit: str = "USD/DMT"
    provenance: Provenance | None = None
    verification_status: str = "synthetic_test_only"
    source_tag: str = "synthetic"
    route_id: str | None = None
    vessel_class: str | None = None
    commodity: str | None = None
    as_of_date: date | None = None
    target_date: date | None = None

    def __post_init__(self) -> None:
        _nonblank(self.scenario_id, "scenario_id")
        _nonblank(self.quantile_id, "quantile_id")
        if self.quantile_id not in {"q10", "q50", "q90"}:
            raise ValueError("quantile_id must be q10, q50 or q90.")
        try:
            rate = self.freight_rate if isinstance(self.freight_rate, Decimal) else Decimal(str(self.freight_rate))
        except Exception as error:
            raise ValueError("freight_rate must be numeric.") from error
        if not rate.is_finite() or rate <= 0:
            raise ValueError("freight_rate must be finite and positive.")
        object.__setattr__(self, "freight_rate", rate)
        if self.rate_unit != f"{self.currency}/DMT":
            raise ValueError("Freight scenario unit must use currency/DMT.")
        weight = _finite_number(self.probability_weight, "probability_weight")
        if weight < 0 or weight > 1:
            raise ValueError("probability_weight must be in [0, 1].")
        object.__setattr__(self, "probability_weight", weight)
        if self.forecast is not None:
            if self.forecast.currency != self.currency or self.forecast.rate_unit != self.rate_unit:
                raise ValueError("Freight scenario and forecast have contradictory units.")


@dataclass(frozen=True)
class JointScenario:
    joint_scenario_id: str
    freight_scenario: FreightScenario
    congestion_scenario: CongestionScenario | None
    probability_weight: float
    dependence_policy: DependencePolicy
    provenance_reference: str
    supplied_joint_distribution: bool = False

    def __post_init__(self) -> None:
        _nonblank(self.joint_scenario_id, "joint_scenario_id")
        _nonblank(self.provenance_reference, "provenance_reference")
        if not isinstance(self.dependence_policy, DependencePolicy):
            try:
                object.__setattr__(
                    self, "dependence_policy",
                    DependencePolicy(self.dependence_policy),
                )
            except (TypeError, ValueError) as error:
                raise ValueError("Unknown dependence policy.") from error
        if self.dependence_policy is DependencePolicy.INDEPENDENCE and self.supplied_joint_distribution:
            raise ValueError("Independence policy cannot use a supplied joint distribution.")
        if self.dependence_policy is DependencePolicy.SUPPLIED_JOINT and not self.supplied_joint_distribution:
            raise ValueError("supplied_joint_distribution must be true for supplied-joint policy.")
        weight = _finite_number(self.probability_weight, "probability_weight")
        if weight < 0 or weight > 1:
            raise ValueError("Joint scenario probability must be in [0, 1].")
        object.__setattr__(self, "probability_weight", weight)


@dataclass(frozen=True)
class BookingOption:
    option_id: str
    booking_offset_days: int
    booking_alternative: BookingAlternative
    spot_freight_rate: Decimal | None = None
    forecast: CalibratedForecast | None = None
    currency: str = "USD"
    rate_unit: str = "USD/DMT"
    provenance_reference: str = "not supplied"
    verification_status: str = "synthetic_test_only"
    source_tag: str = "synthetic"
    booking_date: date | None = None
    vessel_available_date: date | None = None
    loading_window_start: date | None = None
    loading_window_end: date | None = None
    contractual_laycan_start: date | None = None
    contractual_laycan_end: date | None = None
    final_delivery_deadline: date | None = None

    def __post_init__(self) -> None:
        _nonblank(self.option_id, "option_id")
        if not isinstance(self.booking_alternative, BookingAlternative):
            try:
                object.__setattr__(
                    self, "booking_alternative",
                    BookingAlternative(self.booking_alternative),
                )
            except (TypeError, ValueError) as error:
                raise ValueError("Unknown booking alternative.") from error
        expected = {BookingAlternative.NOW: 0, BookingAlternative.AFTER_30_DAYS: 30, BookingAlternative.AFTER_60_DAYS: 60}
        if self.booking_offset_days != expected[self.booking_alternative]:
            raise ValueError("booking_offset_days contradicts booking_alternative.")
        if self.booking_alternative is BookingAlternative.NOW:
            if self.spot_freight_rate is None:
                raise MissingRequiredDataError(("explicit spot_freight_rate for booking now",))
            try:
                spot = self.spot_freight_rate if isinstance(self.spot_freight_rate, Decimal) else Decimal(str(self.spot_freight_rate))
            except Exception as error:
                raise ValueError("Spot freight rate must be numeric.") from error
            if not spot.is_finite() or spot <= 0:
                raise ValueError("Spot freight rate must be finite and positive.")
            object.__setattr__(self, "spot_freight_rate", spot)
        if self.booking_alternative is not BookingAlternative.NOW and self.forecast is None:
            raise MissingRequiredDataError(("forecast for future booking alternative",))
        if self.forecast is not None and (self.forecast.currency != self.currency or self.forecast.rate_unit != self.rate_unit):
            raise ValueError("Booking forecast has a contradictory currency or unit.")
        if self.booking_alternative is BookingAlternative.AFTER_30_DAYS and self.forecast is not None:
            if self.forecast.horizon_days != 30:
                raise ValueError("A 30-day booking alternative requires a 30-day forecast.")
        if self.booking_alternative is BookingAlternative.AFTER_60_DAYS and self.forecast is not None:
            if self.forecast.horizon_days != 60:
                raise ValueError("A 60-day booking alternative requires a 60-day forecast.")


def propagate_booking_schedule(
    option: BookingOption,
    *,
    decision_origin: date,
    vessel_ready_offset_days: int = 0,
    sailing_offset_days: int = 0,
    estimated_sailing_duration_days: float = 0.0,
    transfer_duration_days: float = 0.0,
    loading_duration_days: float = 0.0,
) -> BookingOption:
    """Create an explicitly shifted booking schedule; it does not mutate ETA implicitly."""
    if not isinstance(decision_origin, date) or isinstance(decision_origin, datetime):
        raise ValueError("decision_origin must be a date.")
    for name, value in (
        ("vessel_ready_offset_days", vessel_ready_offset_days),
        ("sailing_offset_days", sailing_offset_days),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a nonnegative integer.")
    for name, value in (
        ("estimated_sailing_duration_days", estimated_sailing_duration_days),
        ("transfer_duration_days", transfer_duration_days),
        ("loading_duration_days", loading_duration_days),
    ):
        number = _finite_number(value, name)
        if number < 0:
            raise ValueError(f"{name} must not be negative.")
    booking_date = decision_origin + timedelta(days=option.booking_offset_days)
    vessel_available = booking_date + timedelta(days=vessel_ready_offset_days)
    loading_start = vessel_available + timedelta(days=sailing_offset_days)
    loading_end = loading_start + timedelta(days=loading_duration_days)
    departure = loading_end + timedelta(days=transfer_duration_days)
    estimated_arrival = departure + timedelta(days=estimated_sailing_duration_days)
    if option.contractual_laycan_end is not None:
        if vessel_available > option.contractual_laycan_end:
            raise ValueError("Booking delay invalidates vessel availability within the laycan.")
        if loading_start > option.contractual_laycan_end:
            raise ValueError("Booking delay invalidates the loading window within the laycan.")
    if option.contractual_laycan_start is not None:
        if vessel_available < option.contractual_laycan_start:
            raise ValueError("Booking delay makes vessel availability precede the laycan.")
    if option.final_delivery_deadline is not None and estimated_arrival > option.final_delivery_deadline:
        raise ValueError("Booking delay causes estimated arrival after the delivery deadline.")
    if option.booking_alternative is not BookingAlternative.NOW:
        if option.forecast is None:
            raise MissingRequiredDataError(("forecast for future booking alternative",))
        if booking_date > option.forecast.as_of_date + timedelta(days=option.booking_offset_days):
            raise ValueError("Future booking uses a forecast inconsistent with its horizon origin.")
    return BookingOption(
        option_id=option.option_id,
        booking_offset_days=option.booking_offset_days,
        booking_alternative=option.booking_alternative,
        spot_freight_rate=option.spot_freight_rate,
        forecast=option.forecast,
        currency=option.currency,
        rate_unit=option.rate_unit,
        provenance_reference=option.provenance_reference,
        verification_status=option.verification_status,
        source_tag=option.source_tag,
        booking_date=booking_date,
        vessel_available_date=vessel_available,
        loading_window_start=loading_start,
        loading_window_end=loading_end,
        contractual_laycan_start=option.contractual_laycan_start,
        contractual_laycan_end=option.contractual_laycan_end,
        final_delivery_deadline=option.final_delivery_deadline,
    )


@dataclass(frozen=True)
class ScenarioCostBreakdown:
    scenario_id: str
    probability_weight: float
    freight_cost: float
    port_charges: float
    handling_cost: float
    tidal_waiting_cost: float
    congestion_waiting_cost: float
    demurrage_cost: float
    lighterage_cost: float
    transshipment_cost: float
    onward_delivery_cost: float
    other_cost: float
    total_cost: float
    currency: str
    demurrage_days: float
    feasible: bool
    rejection_reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _nonblank(self.scenario_id, "scenario_id")
        _nonblank(self.currency, "currency")
        weight = _finite_number(self.probability_weight, "probability_weight")
        if weight < 0 or weight > 1:
            raise ValueError("probability_weight must be in [0, 1].")
        object.__setattr__(self, "probability_weight", weight)
        for field_name in (
            "freight_cost", "port_charges", "handling_cost",
            "tidal_waiting_cost", "congestion_waiting_cost",
            "demurrage_cost", "lighterage_cost", "transshipment_cost",
            "onward_delivery_cost", "other_cost", "total_cost", "demurrage_days",
        ):
            value = _finite_number(getattr(self, field_name), field_name)
            if value < 0:
                raise ValueError(f"{field_name} must not be negative.")
            object.__setattr__(self, field_name, value)
        if not isinstance(self.feasible, bool):
            raise ValueError("feasible must be a boolean.")
        object.__setattr__(self, "rejection_reasons", tuple(self.rejection_reasons))


@dataclass(frozen=True)
class ExpectedCostBreakdown:
    expected_total_cost: float
    expected_freight_cost: float
    expected_demurrage: float
    currency: str
    scenario_costs: tuple[ScenarioCostBreakdown, ...]

    def __post_init__(self) -> None:
        _nonblank(self.currency, "currency")
        for field_name in ("expected_total_cost", "expected_freight_cost", "expected_demurrage"):
            value = _finite_number(getattr(self, field_name), field_name)
            if value < 0:
                raise ValueError(f"{field_name} must not be negative.")
            object.__setattr__(self, field_name, value)
        object.__setattr__(self, "scenario_costs", tuple(self.scenario_costs))
        weights = sum(cost.probability_weight for cost in self.scenario_costs)
        if not math.isclose(weights, 1.0, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("Scenario probabilities must sum to one.")


@dataclass(frozen=True)
class RiskMetrics:
    expected_cost: float
    minimum_scenario_cost: float
    maximum_scenario_cost: float
    expected_freight_cost: float
    expected_demurrage: float
    probability_weighted_standard_deviation: float
    probability_of_exceeding_budget: float | None = None
    cvar: float | None = None
    cvar_confidence_level: float | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "expected_cost", "minimum_scenario_cost", "maximum_scenario_cost",
            "expected_freight_cost", "expected_demurrage",
            "probability_weighted_standard_deviation",
        ):
            value = _finite_number(getattr(self, field_name), field_name)
            if value < 0:
                raise ValueError(f"{field_name} must not be negative.")
            object.__setattr__(self, field_name, value)
        for field_name in ("probability_of_exceeding_budget",):
            value = getattr(self, field_name)
            if value is not None:
                number = _finite_number(value, field_name)
                if number < 0 or number > 1:
                    raise ValueError(f"{field_name} must be in [0, 1].")
                object.__setattr__(self, field_name, number)


@dataclass(frozen=True)
class StochasticCandidatePlan:
    candidate_id: str
    complete_plan: object
    booking_option: BookingOption
    cost_breakdown: ExpectedCostBreakdown
    risk_metrics: RiskMetrics
    feasibility_status: FeasibilityStatus
    rejection_reasons: tuple[str, ...] = ()
    classification: DataClassification = DataClassification.SYNTHETIC

    def __post_init__(self) -> None:
        _nonblank(self.candidate_id, "candidate_id")
        object.__setattr__(self, "rejection_reasons", tuple(self.rejection_reasons))
        if not isinstance(self.feasibility_status, FeasibilityStatus):
            object.__setattr__(
                self, "feasibility_status",
                FeasibilityStatus(self.feasibility_status),
            )
        if not isinstance(self.classification, DataClassification):
            object.__setattr__(
                self, "classification",
                DataClassification(self.classification),
            )


@dataclass(frozen=True)
class StochasticOptimizationInput:
    cargo: CargoRequest
    candidate_plans: tuple[object, ...]
    freight_scenarios: tuple[FreightScenario, ...]
    congestion_scenarios: tuple[CongestionScenario, ...]
    joint_scenarios: tuple[JointScenario, ...]
    booking_options: tuple[BookingOption, ...]
    evaluation_date: date
    validation_mode: ValidationMode
    currency: str
    dependence_policy: DependencePolicy = DependencePolicy.UNSPECIFIED
    budget: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "candidate_plans", tuple(self.candidate_plans))
        object.__setattr__(self, "freight_scenarios", tuple(self.freight_scenarios))
        object.__setattr__(self, "congestion_scenarios", tuple(self.congestion_scenarios))
        object.__setattr__(self, "joint_scenarios", tuple(self.joint_scenarios))
        object.__setattr__(self, "booking_options", tuple(self.booking_options))
        if not isinstance(self.evaluation_date, date) or isinstance(self.evaluation_date, datetime):
            raise ValueError("evaluation_date must be a date.")
        if not isinstance(self.validation_mode, ValidationMode):
            object.__setattr__(self, "validation_mode", ValidationMode(self.validation_mode))
        if not isinstance(self.dependence_policy, DependencePolicy):
            object.__setattr__(self, "dependence_policy", DependencePolicy(self.dependence_policy))
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter currency code.")
        if self.budget is not None:
            budget = _finite_number(self.budget, "budget")
            if budget < 0:
                raise ValueError("budget must not be negative.")
            object.__setattr__(self, "budget", budget)
        validate_scenario_probability_set(
            "freight",
            tuple((scenario.scenario_id, scenario.probability_weight) for scenario in self.freight_scenarios),
        )
        validate_scenario_probability_set(
            "joint",
            tuple((scenario.joint_scenario_id, scenario.probability_weight) for scenario in self.joint_scenarios),
        )


@dataclass(frozen=True)
class StochasticOptimizationResult:
    status: SolverStatus
    solver_name: str
    solver_version: str | None
    objective_value: float | None
    currency: str
    solve_duration_seconds: float
    evaluated_candidates: int
    feasible_candidates: int
    candidate_plans: tuple[StochasticCandidatePlan, ...]
    selected_plan: StochasticCandidatePlan | None
    runner_up_candidate_id: str | None
    runner_up_cost: float | None
    equivalent_optimal_candidate_ids: tuple[str, ...]
    variable_count: int
    constraint_count: int
    diagnostics: Mapping[str, object]

    def __post_init__(self) -> None:
        if not isinstance(self.status, SolverStatus):
            object.__setattr__(self, "status", SolverStatus(self.status))
        _nonblank(self.solver_name, "solver_name")
        _nonblank(self.currency, "currency")
        object.__setattr__(self, "candidate_plans", tuple(self.candidate_plans))
        object.__setattr__(
            self, "equivalent_optimal_candidate_ids",
            tuple(self.equivalent_optimal_candidate_ids),
        )
        for field_name in ("solve_duration_seconds", "objective_value", "runner_up_cost"):
            value = getattr(self, field_name)
            if value is not None:
                number = _finite_number(value, field_name)
                if number < 0:
                    raise ValueError(f"{field_name} must not be negative.")
                object.__setattr__(self, field_name, number)
