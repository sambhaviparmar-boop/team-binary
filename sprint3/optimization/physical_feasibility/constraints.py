"""Fail-closed physical vessel/port feasibility checks; no cost optimization."""

from datetime import date, datetime
from typing import Mapping, Protocol, Sequence

from sprint3.optimization.final_recommendation.api_contract import OptimizationRequest
from sprint3.optimization.cargo_request.schemas import (
    BerthSpec,
    CargoRequest,
    ConstraintDetail,
    ConstraintViolation,
    DataStatus,
    FeasibilityResult,
    FeasibilityStatus,
    HandlingMode,
    OptimizationInput,
    PortConstraint,
    Provenance,
    TideWindow,
    ValidationMode,
    VesselSpec,
    WeightBasis,
    MissingRequiredDataError,
)
from sprint3.optimization.physical_feasibility.vessel_intake import assess_cargo_at_draft, convert_quantity_basis


class ConstraintEvaluator(Protocol):
    def evaluate(
        self,
        request: OptimizationRequest,
        reference_data: Mapping[str, object],
    ) -> tuple[ConstraintViolation, ...]: ...


def _detail(
    name: str,
    status: FeasibilityStatus,
    *,
    actual: object | None = None,
    allowed: object | None = None,
    unit: str | None = None,
    margin: float | None = None,
    reason: str | None = None,
    provenance: Provenance | None = None,
) -> ConstraintDetail:
    return ConstraintDetail(
        constraint_name=name,
        status=status,
        actual_value=actual,
        allowed_value=allowed,
        unit=unit,
        margin=margin,
        rejection_reason=reason,
        data_provenance=provenance.source_reference if provenance else None,
    )


def _eligible_source(
    provenance: Provenance,
    verification_status: str,
    source_tag: str,
    mode: ValidationMode,
) -> bool:
    if mode is ValidationMode.OPERATIONAL:
        return (
            provenance.data_status is DataStatus.VERIFIED
            and verification_status == "verified"
            and source_tag == "verified"
        )
    return (
        provenance.data_status is DataStatus.VERIFIED
        and verification_status == "verified"
        and source_tag == "verified"
    ) or (
        provenance.data_status is DataStatus.ASSUMED
        and verification_status.startswith("synthetic_")
        and source_tag == "synthetic"
    )


def _source_check(
    name: str,
    provenance: Provenance,
    verification_status: str,
    source_tag: str,
    mode: ValidationMode,
    evaluation_date: date,
) -> tuple[ConstraintDetail, ...]:
    result: list[ConstraintDetail] = []
    eligible = _eligible_source(provenance, verification_status, source_tag, mode)
    if not eligible:
        result.append(
            _detail(
                f"{name}_source_eligibility",
                FeasibilityStatus.UNSUPPORTED,
                actual=f"{provenance.data_status.value}/{source_tag}/{verification_status}",
                allowed=(
                    "verified records"
                    if mode is ValidationMode.OPERATIONAL
                    else "verified or explicitly synthetic test records"
                ),
                reason="Reference record is not eligible in the selected validation mode.",
                provenance=provenance,
            )
        )
        return tuple(result)
    if mode is ValidationMode.OPERATIONAL and (
        provenance.effective_from is None or provenance.effective_to is None
    ):
        result.append(
            _detail(
                f"{name}_effective_dates",
                FeasibilityStatus.INSUFFICIENT_DATA,
                actual=(provenance.effective_from, provenance.effective_to),
                allowed="effective_from and effective_to",
                reason="Operational reference data must have explicit effective dates.",
                provenance=provenance,
            )
        )
    elif (
        provenance.effective_from is not None
        and evaluation_date < provenance.effective_from
    ) or (
        provenance.effective_to is not None
        and evaluation_date > provenance.effective_to
    ):
        result.append(
            _detail(
                f"{name}_effective_dates",
                FeasibilityStatus.INSUFFICIENT_DATA,
                actual=evaluation_date.isoformat(),
                allowed=(provenance.effective_from, provenance.effective_to),
                reason="Reference record is not effective on the evaluation date.",
                provenance=provenance,
            )
        )
    else:
        result.append(
            _detail(
                f"{name}_source_eligibility",
                FeasibilityStatus.FEASIBLE,
                actual=f"{provenance.data_status.value}/{source_tag}/{verification_status}",
                allowed="eligible source for selected validation mode",
                provenance=provenance,
            )
        )
    return tuple(result)


def _missing(
    name: str,
    provenance: Provenance,
    fields: Sequence[str],
) -> tuple[ConstraintDetail, ...]:
    return tuple(
        _detail(
            f"{name}.{field}",
            FeasibilityStatus.INSUFFICIENT_DATA,
            allowed="source-backed value",
            reason=f"Mandatory reference field {field} is missing.",
            provenance=provenance,
        )
        for field in fields
    )


def _candidate_windows(
    port: PortConstraint,
    windows: Sequence[TideWindow],
    evaluation_date: date,
) -> tuple[TideWindow | None, ...]:
    if not port.requires_tide_window:
        return (None,)
    matches = tuple(
        window
        for window in windows
        if window.port_id == port.port_id
        and (
            port.berth is None
            or window.berth_id is None
            or window.berth_id == port.berth.berth_id
        )
        and window.starts_at.date() <= evaluation_date <= window.ends_at.date()
    )
    return matches or (None,)


def _overall_status(details: Sequence[ConstraintDetail]) -> FeasibilityStatus:
    statuses = {detail.status for detail in details}
    if FeasibilityStatus.INFEASIBLE in statuses:
        return FeasibilityStatus.INFEASIBLE
    if FeasibilityStatus.UNSUPPORTED in statuses:
        return FeasibilityStatus.UNSUPPORTED
    if FeasibilityStatus.INSUFFICIENT_DATA in statuses:
        return FeasibilityStatus.INSUFFICIENT_DATA
    return FeasibilityStatus.FEASIBLE


def _evaluate_one(
    cargo: CargoRequest,
    vessel: VesselSpec,
    port: PortConstraint,
    tide_window: TideWindow | None,
    evaluation_date: date,
    mode: ValidationMode,
) -> FeasibilityResult:
    details: list[ConstraintDetail] = []
    details.extend(
        _source_check(
            f"vessel:{vessel.vessel_id}",
            vessel.provenance,
            vessel.verification_status,
            vessel.source_tag,
            mode,
            evaluation_date,
        )
    )
    details.extend(
        _source_check(
            f"port:{port.port_id}",
            port.provenance,
            port.verification_status,
            port.source_tag,
            mode,
            evaluation_date,
        )
    )
    if port.berth is not None:
        details.extend(
            _source_check(
                f"berth:{port.berth.berth_id}",
                port.berth.provenance,
                port.berth.verification_status,
                port.berth.source_tag,
                mode,
                evaluation_date,
            )
        )
    if tide_window is not None:
        details.extend(
            _source_check(
                f"tide:{tide_window.window_id}",
                tide_window.provenance,
                tide_window.verification_status,
                tide_window.source_tag,
                mode,
                evaluation_date,
            )
        )

    if any(detail.status is FeasibilityStatus.UNSUPPORTED for detail in details):
        return _result(vessel, port, tide_window, details, FeasibilityStatus.UNSUPPORTED)
    if any(
        detail.status is FeasibilityStatus.INSUFFICIENT_DATA
        and detail.constraint_name.endswith("_effective_dates")
        for detail in details
    ):
        return _result(
            vessel, port, tide_window, details, FeasibilityStatus.INSUFFICIENT_DATA
        )

    vessel_missing = tuple(
        field
        for field in (
            "dwt_tonnes",
            "usable_cargo_capacity_tonnes",
            "loa_m",
            "beam_m",
            "light_draft_m",
            "laden_draft_m",
            "speed_knots",
        )
        if getattr(vessel, field) is None
    )
    details.extend(_missing(f"vessel:{vessel.vessel_id}", vessel.provenance, vessel_missing))

    if port.requires_tide_window is None:
        details.append(
            _detail(
                f"port:{port.port_id}.requires_tide_window",
                FeasibilityStatus.INSUFFICIENT_DATA,
                allowed="explicit true/false",
                reason="Port tide-restriction policy is missing.",
                provenance=port.provenance,
            )
        )
    elif port.requires_tide_window and tide_window is None:
        details.append(
            _detail(
                f"port:{port.port_id}.tide_window",
                FeasibilityStatus.INSUFFICIENT_DATA,
                allowed="effective, sourced tide window",
                reason="No applicable tide window is available for this port and date.",
                provenance=port.provenance,
            )
        )

    berth = port.berth
    if berth is None:
        details.append(
            _detail(
                f"port:{port.port_id}.berth",
                FeasibilityStatus.INSUFFICIENT_DATA,
                allowed="identified berth with sourced limits and permissions",
                reason="Mandatory berth data is missing.",
                provenance=port.provenance,
            )
        )
        berth_missing: tuple[str, ...] = ()
    else:
        berth_missing = tuple(
            field
            for field, value in (
                ("max_loa_m", berth.max_loa_m),
                ("max_beam_m", berth.max_beam_m),
                ("allowed_commodities", berth.allowed_commodities),
            )
            if value is None
        )
        if cargo.required_berth_type is not None and berth.berth_type is None:
            berth_missing += ("berth_type",)
        details.extend(_missing(f"berth:{berth.berth_id}", berth.provenance, berth_missing))

    if vessel_missing or berth is None:
        return _result(vessel, port, tide_window, details, _overall_status(details))

    cargo_wmt: float | None = None
    try:
        cargo_wmt = convert_quantity_basis(
            cargo.quantity_tonnes,
            from_basis=cargo.weight_basis,
            to_basis=WeightBasis.WMT,
            moisture_percent=cargo.moisture_percent,
        )
    except MissingRequiredDataError as error:
        details.extend(
            _missing("cargo", cargo_provenance(cargo), error.missing_fields)
        )

    if cargo_wmt is None:
        return _result(vessel, port, tide_window, details, _overall_status(details))

    capacity = vessel.usable_cargo_capacity_tonnes
    capacity_margin = capacity - cargo_wmt
    details.append(
        _detail(
            "vessel_cargo_capacity",
            FeasibilityStatus.FEASIBLE if capacity_margin >= 0 else FeasibilityStatus.INFEASIBLE,
            actual=cargo_wmt,
            allowed=capacity,
            unit="WMT",
            margin=capacity_margin,
            reason=(
                None
                if capacity_margin >= 0
                else "Cargo exceeds usable vessel cargo capacity."
            ),
            provenance=vessel.provenance,
        )
    )

    max_draft = port.max_draft_m
    if port.requires_tide_window and tide_window is None:
        max_draft = None
    elif port.requires_tide_window and tide_window is not None:
        if tide_window.allowable_draft_m is None:
            details.extend(
                _missing(
                    f"tide:{tide_window.window_id}",
                    tide_window.provenance,
                    ("allowable_draft_m",),
                )
            )
        else:
            max_draft = (
                tide_window.allowable_draft_m
                if max_draft is None
                else min(max_draft, tide_window.allowable_draft_m)
            )
    if max_draft is None:
        details.extend(_missing(f"port:{port.port_id}", port.provenance, ("max_draft_m",)))
    elif max_draft < vessel.light_draft_m:
        details.append(
            _detail(
                "vessel_minimum_light_draft",
                FeasibilityStatus.INFEASIBLE,
                actual=vessel.light_draft_m,
                allowed=max_draft,
                unit="m",
                margin=max_draft - vessel.light_draft_m,
                reason="Allowable draft is below the vessel light draft.",
                provenance=port.provenance,
            )
        )
    else:
        intake = assess_cargo_at_draft(vessel, cargo_wmt, max_draft)
        draft_status = (
            FeasibilityStatus.FEASIBLE
            if intake.excess_cargo_tonnes == 0
            else FeasibilityStatus.INFEASIBLE
        )
        details.append(
            _detail(
                "vessel_loaded_draft",
                draft_status,
                actual=intake.loaded_draft_m,
                allowed=max_draft,
                unit="m",
                margin=(
                    max_draft - intake.loaded_draft_m
                    if intake.loaded_draft_m is not None
                    else None
                ),
                reason=(
                    None
                    if draft_status is FeasibilityStatus.FEASIBLE
                    else (
                        f"Draft-limited intake is {intake.maximum_cargo_tonnes:.3f} WMT; "
                        f"{intake.excess_cargo_tonnes:.3f} WMT would require separately "
                        "verified lighterage or another transfer option."
                    )
                ),
                provenance=port.provenance,
            )
        )

    if berth.max_loa_m is not None:
        loa_margin = berth.max_loa_m - vessel.loa_m
        details.append(
            _detail(
                "berth_loa",
                FeasibilityStatus.FEASIBLE if loa_margin >= 0 else FeasibilityStatus.INFEASIBLE,
                actual=vessel.loa_m,
                allowed=berth.max_loa_m,
                unit="m",
                margin=loa_margin,
                reason=None if loa_margin >= 0 else "Vessel LOA exceeds berth limit.",
                provenance=berth.provenance,
            )
        )
    if berth.max_beam_m is not None:
        beam_margin = berth.max_beam_m - vessel.beam_m
        details.append(
            _detail(
                "berth_beam",
                FeasibilityStatus.FEASIBLE if beam_margin >= 0 else FeasibilityStatus.INFEASIBLE,
                actual=vessel.beam_m,
                allowed=berth.max_beam_m,
                unit="m",
                margin=beam_margin,
                reason=None if beam_margin >= 0 else "Vessel beam exceeds berth limit.",
                provenance=berth.provenance,
            )
        )
    if port.max_dwt_tonnes is not None:
        dwt_margin = port.max_dwt_tonnes - vessel.dwt_tonnes
        details.append(
            _detail(
                "port_dwt",
                FeasibilityStatus.FEASIBLE if dwt_margin >= 0 else FeasibilityStatus.INFEASIBLE,
                actual=vessel.dwt_tonnes,
                allowed=port.max_dwt_tonnes,
                unit="tonnes DWT",
                margin=dwt_margin,
                reason=None if dwt_margin >= 0 else "Vessel DWT exceeds port restriction.",
                provenance=port.provenance,
            )
        )

    if berth.allowed_commodities is not None:
        if cargo.commodity not in berth.allowed_commodities:
            details.append(
                _detail(
                    "berth_commodity",
                    FeasibilityStatus.INFEASIBLE,
                    actual=cargo.commodity,
                    allowed=sorted(berth.allowed_commodities),
                    reason="Commodity is not listed as permitted for this berth.",
                    provenance=berth.provenance,
                )
            )
        else:
            details.append(
                _detail(
                    "berth_commodity",
                    FeasibilityStatus.FEASIBLE,
                    actual=cargo.commodity,
                    allowed=sorted(berth.allowed_commodities),
                    provenance=berth.provenance,
                )
            )
    if berth.allowed_vessel_classes is not None:
        class_ok = vessel.vessel_class in berth.allowed_vessel_classes
        details.append(
            _detail(
                "berth_vessel_class",
                FeasibilityStatus.FEASIBLE if class_ok else FeasibilityStatus.INFEASIBLE,
                actual=vessel.vessel_class,
                allowed=sorted(berth.allowed_vessel_classes),
                reason=None if class_ok else "Vessel class is not compatible with this berth.",
                provenance=berth.provenance,
            )
        )
    if cargo.required_berth_type is not None and berth.berth_type is not None:
        type_ok = cargo.required_berth_type == berth.berth_type
        details.append(
            _detail(
                "berth_type",
                FeasibilityStatus.FEASIBLE if type_ok else FeasibilityStatus.INFEASIBLE,
                actual=berth.berth_type,
                allowed=cargo.required_berth_type,
                reason=None if type_ok else "Berth type does not match the cargo requirement.",
                provenance=berth.provenance,
            )
        )
    return _result(vessel, port, tide_window, details, _overall_status(details))


def cargo_provenance(cargo: CargoRequest) -> Provenance:
    return Provenance(
        source_reference=f"cargo request {cargo.request_id}",
        data_status=DataStatus.ASSUMED,
    )


def _result(
    vessel: VesselSpec,
    port: PortConstraint,
    tide_window: TideWindow | None,
    details: Sequence[ConstraintDetail],
    status: FeasibilityStatus,
) -> FeasibilityResult:
    return FeasibilityResult(
        vessel_id=vessel.vessel_id,
        port_id=port.port_id,
        berth_id=port.berth.berth_id if port.berth else None,
        tide_window_id=tide_window.window_id if tide_window else None,
        handling_mode=HandlingMode.DIRECT,
        status=status,
        constraints=tuple(details),
    )


def evaluate_candidate_feasibility(
    cargo_request: CargoRequest,
    candidate_vessels: Sequence[VesselSpec],
    candidate_ports: Sequence[PortConstraint],
    *,
    evaluation_date: date,
    validation_mode: ValidationMode = ValidationMode.DEVELOPMENT,
    tide_windows: Sequence[TideWindow] = (),
) -> tuple[FeasibilityResult, ...]:
    """Enumerate direct vessel/port/berth/tide candidates without optimizing cost."""
    if not candidate_vessels:
        raise MissingRequiredDataError(("candidate_vessels",))
    if not candidate_ports:
        raise MissingRequiredDataError(("candidate_ports",))
    if not isinstance(evaluation_date, date) or isinstance(evaluation_date, datetime):
        raise ValueError("evaluation_date must be a date.")
    try:
        mode = ValidationMode(validation_mode)
    except (TypeError, ValueError) as error:
        raise ValueError("validation_mode must be development or operational.") from error
    results: list[FeasibilityResult] = []
    for vessel in candidate_vessels:
        for port in candidate_ports:
            for window in _candidate_windows(port, tide_windows, evaluation_date):
                results.append(
                    _evaluate_one(
                        cargo_request,
                        vessel,
                        port,
                        window,
                        evaluation_date,
                        mode,
                    )
                )
    return tuple(results)


def evaluate_optimization_input(
    request: OptimizationInput,
) -> tuple[FeasibilityResult, ...]:
    return evaluate_candidate_feasibility(
        request.cargo,
        request.candidate_vessels,
        request.candidate_ports,
        evaluation_date=request.evaluation_date,
        validation_mode=request.validation_mode,
        tide_windows=request.tide_windows,
    )


