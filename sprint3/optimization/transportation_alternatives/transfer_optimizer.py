"""Feasibility and cost evaluation for complete synthetic transfer alternatives."""

from dataclasses import dataclass
from datetime import date, timedelta
import math

from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.optimization.cost_and_uncertainty.cost_calculator import (
    MissingCostDataError,
    calculate_scoped_cost_breakdown,
    calculate_shipping_leg_cost,
    combine_cost_breakdowns,
)
from sprint3.optimization.cargo_request.schemas import (
    CargoRequest,
    CostBreakdown,
    DataStatus,
    DraftLimitKind,
    FeasibilityStatus,
    HandlingMode,
    LighterageDecision,
    PortConstraint,
    Provenance,
    ShippingLeg,
    TideSlotCandidate,
    TideWindow,
    TransferService,
    TransshipmentDecision,
    ValidationMode,
    VesselSpec,
    WaitingDecision,
    WeightBasis,
    MissingRequiredDataError,
)
from sprint3.optimization.physical_feasibility.vessel_intake import (
    convert_quantity_basis,
    estimate_loaded_draft,
    maximum_cargo_intake,
)


@dataclass(frozen=True)
class LighterageRequest:
    cargo: CargoRequest
    loading_port: PortConstraint
    destination_port: PortConstraint
    mother_leg: ShippingLeg
    lightered_cargo_leg: ShippingLeg
    service: TransferService
    allowable_draft_m: float
    evaluation_date: date
    validation_mode: ValidationMode
    currency: str
    waiting_decisions: tuple[WaitingDecision, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "waiting_decisions", tuple(self.waiting_decisions))
        if not isinstance(self.evaluation_date, date):
            raise ValueError("evaluation_date must be a date.")
        if not isinstance(self.validation_mode, ValidationMode):
            object.__setattr__(
                self, "validation_mode", ValidationMode(self.validation_mode)
            )
        if not math.isfinite(self.allowable_draft_m) or self.allowable_draft_m <= 0:
            raise ValueError("allowable_draft_m must be finite and positive.")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter code.")


@dataclass(frozen=True)
class LighterageEvaluation:
    status: FeasibilityStatus
    decision: LighterageDecision
    legs: tuple[ShippingLeg, ...]
    cost_breakdown: CostBreakdown | None
    reasons: tuple[str, ...]
    cost_error: str | None


@dataclass(frozen=True)
class TransshipmentRequest:
    cargo: CargoRequest
    service: TransferService
    legs: tuple[ShippingLeg, ...]
    intermediate_port_id: str
    evaluation_date: date
    validation_mode: ValidationMode
    currency: str
    storage_duration_hours: float
    waiting_decisions: tuple[WaitingDecision, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "legs", tuple(self.legs))
        object.__setattr__(self, "waiting_decisions", tuple(self.waiting_decisions))
        if len(self.legs) != 2:
            raise ValueError(
                "Exactly two explicit shipping legs are supported; multi-voyage plans are unsupported."
            )
        if not self.intermediate_port_id.strip():
            raise ValueError("intermediate_port_id is required.")
        if not isinstance(self.evaluation_date, date):
            raise ValueError("evaluation_date must be a date.")
        if not isinstance(self.validation_mode, ValidationMode):
            object.__setattr__(
                self, "validation_mode", ValidationMode(self.validation_mode)
            )
        if not math.isfinite(self.storage_duration_hours) or self.storage_duration_hours < 0:
            raise ValueError("storage_duration_hours must be finite and nonnegative.")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three-letter code.")


@dataclass(frozen=True)
class TransshipmentEvaluation:
    status: FeasibilityStatus
    decision: TransshipmentDecision
    legs: tuple[ShippingLeg, ...]
    cost_breakdown: CostBreakdown | None
    reasons: tuple[str, ...]
    cost_error: str | None


def _wmt_quantity(quantity: float, basis: WeightBasis, cargo: CargoRequest) -> float:
    return convert_quantity_basis(
        quantity,
        from_basis=basis,
        to_basis=WeightBasis.WMT,
        moisture_percent=cargo.moisture_percent,
    )


def _cargo_wmt(cargo: CargoRequest, quantity_wmt: float | None = None) -> CargoRequest:
    quantity = (
        quantity_wmt
        if quantity_wmt is not None
        else _wmt_quantity(cargo.quantity_tonnes, cargo.weight_basis, cargo)
    )
    return CargoRequest(
        request_id=cargo.request_id,
        quantity_tonnes=quantity,
        commodity=cargo.commodity,
        weight_basis=WeightBasis.WMT,
        moisture_percent=cargo.moisture_percent,
        required_berth_type=cargo.required_berth_type,
    )


def _effective_tide_window(
    slot: TideSlotCandidate | None,
) -> tuple[TideWindow | None, str | None, FeasibilityStatus | None]:
    if slot is None:
        return None, None, None
    if slot.draft_limit_kind is None or slot.under_keel_clearance_included is None:
        return None, "Tide draft/UKC semantics are missing.", FeasibilityStatus.INSUFFICIENT_DATA
    if slot.draft_limit_kind is DraftLimitKind.TIDE_HEIGHT:
        return (
            None,
            "Tide height cannot be used as vessel draft without a sourced conversion.",
            FeasibilityStatus.UNSUPPORTED,
        )
    if (
        slot.draft_limit_kind is DraftLimitKind.ALLOWABLE_DRAFT
        and not slot.under_keel_clearance_included
    ):
        return (
            None,
            "Allowable draft excluding UKC requires an explicit sourced adjustment.",
            FeasibilityStatus.INSUFFICIENT_DATA,
        )
    allowable = slot.effective_allowable_draft_m()
    if allowable is None:
        return None, "A source-backed effective draft limit is unavailable.", FeasibilityStatus.INSUFFICIENT_DATA
    source = slot.window
    return (
        TideWindow(
            window_id=source.window_id,
            port_id=source.port_id,
            starts_at=source.starts_at,
            ends_at=source.ends_at,
            tide_type=source.tide_type,
            allowable_draft_m=allowable,
            datum=source.datum,
            provenance=source.provenance,
            verification_status=source.verification_status,
            source_tag=source.source_tag,
            berth_id=source.berth_id,
        ),
        None,
        None,
    )


def _source_eligible(
    provenance: Provenance,
    verification_status: str,
    source_tag: str,
    mode: ValidationMode,
    evaluation_date: date,
) -> tuple[FeasibilityStatus | None, str | None]:
    verified = (
        provenance.data_status is DataStatus.VERIFIED
        and verification_status == "verified"
        and source_tag == "verified"
    )
    synthetic = (
        mode is ValidationMode.DEVELOPMENT
        and provenance.data_status is DataStatus.ASSUMED
        and verification_status.startswith("synthetic_")
        and source_tag == "synthetic"
    )
    if not (verified or synthetic):
        return FeasibilityStatus.UNSUPPORTED, "Transfer service source is not eligible."
    if (
        provenance.effective_from is not None
        and evaluation_date < provenance.effective_from
    ) or (
        provenance.effective_to is not None
        and evaluation_date > provenance.effective_to
    ):
        return FeasibilityStatus.INSUFFICIENT_DATA, "Transfer service is not effective on the evaluation date."
    if mode is ValidationMode.OPERATIONAL and (
        provenance.effective_from is None or provenance.effective_to is None
    ):
        return FeasibilityStatus.INSUFFICIENT_DATA, "Operational transfer service requires effective dates."
    return None, None


def _check_transfer_service(
    service: TransferService,
    mode: HandlingMode,
    cargo: CargoRequest,
    quantity_tonnes: float,
    evaluation_date: date,
    validation_mode: ValidationMode,
) -> tuple[FeasibilityStatus | None, tuple[str, ...]]:
    source_status, source_reason = _source_eligible(
        service.provenance,
        service.verification_status,
        service.source_tag,
        validation_mode,
        evaluation_date,
    )
    if source_status is not None:
        return source_status, (source_reason or "Transfer service is unsupported.",)
    if service.mode is not mode:
        return FeasibilityStatus.UNSUPPORTED, ("Transfer service mode does not match the requested alternative.",)
    if service.available is False:
        return FeasibilityStatus.INFEASIBLE, ("Transfer service is explicitly unavailable.",)
    if service.available is None:
        return FeasibilityStatus.INSUFFICIENT_DATA, ("Transfer service availability is missing.",)
    missing = tuple(
        name
        for name, value in (
            ("capacity_tonnes", service.capacity_tonnes),
            ("throughput_tonnes_per_day", service.throughput_tonnes_per_day),
            ("loss_percent", service.loss_percent),
            ("delay_hours", service.delay_hours),
            ("allowed_commodities", service.allowed_commodities),
        )
        if value is None
    )
    if missing:
        return FeasibilityStatus.INSUFFICIENT_DATA, (
            f"Missing mandatory transfer service data: {', '.join(missing)}.",
        )
    if cargo.commodity not in service.allowed_commodities:
        return FeasibilityStatus.INFEASIBLE, ("Transfer service does not permit the cargo commodity.",)
    if quantity_tonnes > service.capacity_tonnes:
        return FeasibilityStatus.UNSUPPORTED, (
            "Transfer capacity is insufficient; batching or multiple transfer operations are not modelled.",
        )
    return None, ()


def _leg_tide_requirement(
    leg: ShippingLeg,
    port: PortConstraint,
    slot: TideSlotCandidate | None,
    waiting_decisions: tuple[WaitingDecision, ...],
) -> tuple[FeasibilityStatus | None, tuple[str, ...]]:
    if port.requires_tide_window is not True:
        return None, ()
    if slot is None:
        return FeasibilityStatus.INSUFFICIENT_DATA, (
            f"Required tide slot is missing for port {port.port_id} on leg {leg.leg_id}.",
        )
    decision = next(
        (
            item
            for item in waiting_decisions
            if item.vessel_id == leg.vessel.vessel_id
            and item.port_id == port.port_id
            and item.tide_slot.slot_id == slot.slot_id
        ),
        None,
    )
    if decision is None:
        return FeasibilityStatus.INSUFFICIENT_DATA, (
            f"No evaluated tide/wait decision is supplied for leg {leg.leg_id}, port {port.port_id}.",
        )
    if decision.feasibility_status is not FeasibilityStatus.FEASIBLE:
        return decision.feasibility_status, decision.rejection_reasons or (
            f"Tide/wait decision is not feasible for leg {leg.leg_id}.",
        )
    if decision.estimated_arrival_at != leg.arrival_at:
        return FeasibilityStatus.UNSUPPORTED, (
            f"Tide ETA does not match the explicit arrival time on leg {leg.leg_id}.",
        )
    return None, ()


def _evaluate_leg_endpoint(
    cargo: CargoRequest,
    leg: ShippingLeg,
    port: PortConstraint,
    slot: TideSlotCandidate | None,
    evaluation_date: date,
    validation_mode: ValidationMode,
) -> tuple[FeasibilityStatus, tuple[str, ...]]:
    try:
        endpoint_cargo = _cargo_wmt(cargo, _wmt_quantity(
            leg.cargo_quantity_tonnes, leg.weight_basis, cargo
        ))
    except (MissingRequiredDataError, ValueError) as error:
        return FeasibilityStatus.INSUFFICIENT_DATA, (str(error),)
    tide_windows: tuple[TideWindow, ...] = ()
    if port.requires_tide_window is True:
        tide_window, reason, status = _effective_tide_window(slot)
        if status is not None:
            return status, (reason or "Tide semantics are incomplete.",)
        if tide_window is None:
            return FeasibilityStatus.INSUFFICIENT_DATA, ("Required tide window is missing.",)
        tide_windows = (tide_window,)
        evaluation_date = slot.window.starts_at.date()
    results = evaluate_candidate_feasibility(
        endpoint_cargo,
        (leg.vessel,),
        (port,),
        evaluation_date=evaluation_date,
        validation_mode=validation_mode,
        tide_windows=tide_windows,
    )
    result = results[0]
    reasons = tuple(
        detail.rejection_reason
        for detail in result.constraints
        if detail.status is not FeasibilityStatus.FEASIBLE and detail.rejection_reason
    )
    return result.status, reasons


def _evaluate_leg(
    cargo: CargoRequest,
    leg: ShippingLeg,
    evaluation_date: date,
    validation_mode: ValidationMode,
    waiting_decisions: tuple[WaitingDecision, ...],
) -> tuple[FeasibilityStatus, tuple[str, ...]]:
    all_reasons: list[str] = []
    status = FeasibilityStatus.FEASIBLE
    for port, slot, date_value, endpoint_name in (
        (leg.origin, leg.origin_tide_slot, leg.departure_at.date(), "origin"),
        (leg.destination, leg.destination_tide_slot, leg.arrival_at.date(), "destination"),
    ):
        tide_status, tide_reasons = _leg_tide_requirement(
            leg, port, slot, waiting_decisions
        )
        if tide_status is not None:
            status = _combine_status(status, tide_status)
            all_reasons.extend(tide_reasons)
        endpoint_status, endpoint_reasons = _evaluate_leg_endpoint(
            cargo,
            leg,
            port,
            slot,
            date_value,
            validation_mode,
        )
        status = _combine_status(status, endpoint_status)
        all_reasons.extend(
            f"{endpoint_name}: {reason}" for reason in endpoint_reasons
        )
    if leg.cargo_quantity_tonnes > leg.vessel.usable_cargo_capacity_tonnes:
        status = _combine_status(status, FeasibilityStatus.UNSUPPORTED)
        all_reasons.append(
            f"Leg {leg.leg_id} exceeds single-voyage vessel capacity; multiple voyages are not modelled."
        )
    return status, tuple(dict.fromkeys(all_reasons))


def _combine_status(
    current: FeasibilityStatus, new: FeasibilityStatus
) -> FeasibilityStatus:
    precedence = (
        FeasibilityStatus.INFEASIBLE,
        FeasibilityStatus.UNSUPPORTED,
        FeasibilityStatus.INSUFFICIENT_DATA,
        FeasibilityStatus.FEASIBLE,
    )
    return next(
        item for item in precedence if item in {current, new}
    )


def _transfer_cost(
    cargo: CargoRequest,
    service: TransferService,
    quantity_tonnes: float,
    duration_hours: float,
    storage_hours: float,
    currency: str,
) -> CostBreakdown:
    if not service.cost_parameters:
        raise MissingCostDataError((f"transfer:{service.service_id}.cost_parameters",))
    codes = {charge.cost_code for charge in service.cost_parameters}
    if duration_hours > 0 and not codes.intersection(
        {"transfer", "handling", "lighterage", "transshipment"}
    ):
        raise MissingCostDataError((f"transfer:{service.service_id}.handling_cost",))
    if storage_hours > 0 and "storage" not in codes:
        raise MissingCostDataError((f"transfer:{service.service_id}.storage_cost",))
    quantities: dict[str, float] = {}
    for charge in service.cost_parameters:
        denominator = charge.unit_basis.split("/", maxsplit=1)[1]
        if denominator == "day":
            quantities[charge.cost_code] = (
                storage_hours / 24
                if charge.cost_code == "storage"
                else duration_hours / 24
            )
        elif denominator in {"call", "voyage"}:
            quantities[charge.cost_code] = 1.0
    return calculate_scoped_cost_breakdown(
        cargo,
        service.cost_parameters,
        quantities=quantities,
        currency=currency,
        scope_id=f"transfer:{service.service_id}",
    )


def _waiting_costs(
    waiting_decisions: tuple[WaitingDecision, ...],
    required_legs: tuple[ShippingLeg, ...],
) -> tuple[tuple[CostBreakdown, ...], tuple[str, ...]]:
    required: set[tuple[str, str, str]] = set()
    for leg in required_legs:
        for port, slot in (
            (leg.origin, leg.origin_tide_slot),
            (leg.destination, leg.destination_tide_slot),
        ):
            if port.requires_tide_window is True and slot is not None:
                required.add((leg.vessel.vessel_id, port.port_id, slot.slot_id))
    selected: dict[str, WaitingDecision] = {}
    for decision in waiting_decisions:
        if (
            decision.vessel_id,
            decision.port_id,
            decision.tide_slot.slot_id,
        ) in required:
            selected[decision.option_id] = decision
    errors: list[str] = []
    if len(
        {(d.vessel_id, d.port_id, d.tide_slot.slot_id) for d in selected.values()}
    ) < len(required):
        errors.append("At least one required leg has no tide-window decision.")
    costs: list[CostBreakdown] = []
    for decision in selected.values():
        if decision.cost_error:
            errors.append(f"{decision.option_id}: {decision.cost_error}")
        elif decision.cost_breakdown is None:
            errors.append(f"{decision.option_id}: waiting cost breakdown is missing.")
        else:
            costs.append(decision.cost_breakdown)
    return tuple(costs), tuple(errors)


def evaluate_lighterage(request: LighterageRequest) -> LighterageEvaluation:
    """Assess one complete mother-vessel plus lighter-vessel delivery alternative."""
    try:
        cargo_wmt = _wmt_quantity(
            request.cargo.quantity_tonnes,
            request.cargo.weight_basis,
            request.cargo,
        )
        intake = maximum_cargo_intake(
            request.mother_leg.vessel, request.allowable_draft_m
        )
    except (MissingRequiredDataError, ValueError) as error:
        return _failed_lighterage(request, FeasibilityStatus.INSUFFICIENT_DATA, (str(error),))
    sourced_limits: list[float] = []
    for port, slot in (
        (request.mother_leg.origin, request.mother_leg.origin_tide_slot),
        (request.mother_leg.destination, request.mother_leg.destination_tide_slot),
    ):
        if port.max_draft_m is not None:
            sourced_limits.append(port.max_draft_m)
        if port.requires_tide_window is True:
            if slot is None:
                return _failed_lighterage(
                    request,
                    FeasibilityStatus.INSUFFICIENT_DATA,
                    (f"Draft source is missing a tide slot for {port.port_id}.",),
                    retained=0.0,
                    lightered=0.0,
                    loaded=cargo_wmt,
                )
            window, tide_reason, tide_status = _effective_tide_window(slot)
            if tide_status is not None or window is None:
                return _failed_lighterage(
                    request,
                    tide_status or FeasibilityStatus.INSUFFICIENT_DATA,
                    (tide_reason or "Tide draft source is unavailable.",),
                    retained=0.0,
                    lightered=0.0,
                    loaded=cargo_wmt,
                )
            if window.allowable_draft_m is not None:
                sourced_limits.append(window.allowable_draft_m)
    if not sourced_limits:
        return _failed_lighterage(
            request,
            FeasibilityStatus.INSUFFICIENT_DATA,
            ("No source-backed draft limit supports the lighterage intake calculation.",),
            loaded=cargo_wmt,
        )
    effective_limit = min(sourced_limits)
    if not math.isclose(
        effective_limit, request.allowable_draft_m, rel_tol=1e-10, abs_tol=1e-7
    ):
        return _failed_lighterage(
            request,
            FeasibilityStatus.UNSUPPORTED,
            ("Lighterage allowable draft does not match the most restrictive source-backed leg limit.",),
            loaded=cargo_wmt,
        )
    if not intake.physically_feasible:
        return _failed_lighterage(
            request, FeasibilityStatus.INFEASIBLE, (intake.reason or "Draft infeasible.",)
        )
    retained = min(cargo_wmt, intake.maximum_cargo_tonnes)
    lightered = max(0.0, cargo_wmt - retained)
    if lightered <= 1e-8:
        return _failed_lighterage(
            request,
            FeasibilityStatus.UNSUPPORTED,
            ("No excess cargo requires lighterage; use the direct-shipping alternative.",),
            retained=retained,
            loaded=cargo_wmt,
            post_draft=estimate_loaded_draft(request.mother_leg.vessel, retained),
        )
    if request.service.origin_port_id != request.loading_port.port_id or (
        request.service.destination_port_id != request.destination_port.port_id
    ):
        return _failed_lighterage(
            request,
            FeasibilityStatus.UNSUPPORTED,
            ("Lighterage service route does not match the requested origin and destination.",),
            retained=retained,
            lightered=lightered,
            loaded=cargo_wmt,
        )
    status, reasons = _check_transfer_service(
        request.service,
        HandlingMode.LIGHTERAGE,
        request.cargo,
        lightered,
        request.evaluation_date,
        request.validation_mode,
    )
    if status is not None:
        return _failed_lighterage(
            request, status, reasons, retained=retained, lightered=lightered, loaded=cargo_wmt
        )
    service = request.service
    if request.mother_leg.origin.port_id != request.loading_port.port_id or (
        request.mother_leg.destination.port_id != request.destination_port.port_id
    ):
        reasons = ("Mother-vessel leg does not connect the requested route.",)
        return _failed_lighterage(
            request, FeasibilityStatus.UNSUPPORTED, reasons,
            retained=retained, lightered=lightered, loaded=cargo_wmt
        )
    if request.lightered_cargo_leg.origin.port_id != request.loading_port.port_id or (
        request.lightered_cargo_leg.destination.port_id != request.destination_port.port_id
    ):
        reasons = ("Lightered cargo has no explicit onward leg to the destination.",)
        return _failed_lighterage(
            request, FeasibilityStatus.UNSUPPORTED, reasons,
            retained=retained, lightered=lightered, loaded=cargo_wmt
        )
    if not math.isclose(
        _wmt_quantity(
            request.mother_leg.cargo_quantity_tonnes,
            request.mother_leg.weight_basis,
            request.cargo,
        ),
        retained,
        rel_tol=1e-10,
        abs_tol=1e-6,
    ):
        return _failed_lighterage(
            request, FeasibilityStatus.UNSUPPORTED,
            ("Mother-vessel leg quantity does not equal draft-limited retained cargo.",),
            retained=retained, lightered=lightered, loaded=cargo_wmt
        )
    loss = lightered * service.loss_percent / 100
    delivered_lightered = lightered - loss
    if not math.isclose(
        _wmt_quantity(
            request.lightered_cargo_leg.cargo_quantity_tonnes,
            request.lightered_cargo_leg.weight_basis,
            request.cargo,
        ),
        delivered_lightered,
        rel_tol=1e-10,
        abs_tol=1e-6,
    ):
        return _failed_lighterage(
            request,
            FeasibilityStatus.UNSUPPORTED,
            ("Onward lightered-cargo leg quantity does not equal post-transfer cargo.",),
            retained=retained,
            lightered=lightered,
            loaded=cargo_wmt,
            loss=loss,
        )
    legs = (request.mother_leg, request.lightered_cargo_leg)
    leg_statuses = tuple(
        _evaluate_leg(
            request.cargo,
            leg,
            request.evaluation_date,
            request.validation_mode,
            request.waiting_decisions,
        )
        for leg in legs
    )
    overall = FeasibilityStatus.FEASIBLE
    all_reasons = list(reasons)
    for leg_status, leg_reasons in leg_statuses:
        overall = _combine_status(overall, leg_status)
        all_reasons.extend(leg_reasons)
    if loss > 1e-8:
        overall = _combine_status(overall, FeasibilityStatus.INFEASIBLE)
        all_reasons.append(
            f"Transfer loss leaves a {loss:.6f} WMT shortfall; the requested quantity is not fully delivered."
        )
    cost, cost_error = _calculate_alternative_cost(
        request.cargo, legs, service, lightered, service.delay_hours + (
            lightered / service.throughput_tonnes_per_day * 24
        ), request.waiting_decisions, request.currency,
        evaluation_date=request.evaluation_date, validation_mode=request.validation_mode,
    )
    if cost_error:
        overall = _combine_status(overall, FeasibilityStatus.INSUFFICIENT_DATA)
        all_reasons.append(cost_error)
    post_draft = estimate_loaded_draft(request.mother_leg.vessel, retained)
    decision = LighterageDecision(
        service_id=service.service_id,
        mother_vessel_id=request.mother_leg.vessel.vessel_id,
        onward_leg_id=request.lightered_cargo_leg.leg_id,
        loaded_quantity_wmt=cargo_wmt,
        retained_quantity_wmt=retained,
        lightered_quantity_wmt=lightered,
        delivered_quantity_wmt=cargo_wmt - loss,
        allowable_draft_m=request.allowable_draft_m,
        post_lighterage_draft_m=post_draft,
        transfer_duration_hours=(
            service.delay_hours + lightered / service.throughput_tonnes_per_day * 24
        ),
        feasibility_status=overall,
        cost_breakdown=cost,
        cost_error=cost_error,
        rejection_reasons=tuple(dict.fromkeys(all_reasons)),
        provenance=(service.provenance, request.loading_port.provenance),
        loss_quantity_wmt=loss,
    )
    return LighterageEvaluation(
        overall, decision, legs, cost, decision.rejection_reasons, cost_error
    )


def _failed_lighterage(
    request: LighterageRequest,
    status: FeasibilityStatus,
    reasons: tuple[str, ...],
    *,
    retained: float = 0.0,
    lightered: float = 0.0,
    loaded: float | None = None,
    post_draft: float | None = None,
    loss: float = 0.0,
) -> LighterageEvaluation:
    loaded_quantity = loaded if loaded is not None else 0.0
    if not math.isclose(loaded_quantity, retained + lightered, rel_tol=1e-10, abs_tol=1e-7):
        retained = max(0.0, loaded_quantity - lightered)
    decision = LighterageDecision(
        service_id=request.service.service_id,
        mother_vessel_id=request.mother_leg.vessel.vessel_id,
        onward_leg_id=request.lightered_cargo_leg.leg_id,
        loaded_quantity_wmt=loaded_quantity,
        retained_quantity_wmt=retained,
        lightered_quantity_wmt=lightered,
        delivered_quantity_wmt=max(0.0, loaded_quantity - loss),
        allowable_draft_m=request.allowable_draft_m,
        post_lighterage_draft_m=post_draft,
        transfer_duration_hours=0.0,
        feasibility_status=status,
        cost_breakdown=None,
        cost_error=None,
        rejection_reasons=reasons,
        provenance=(request.service.provenance, request.loading_port.provenance),
        loss_quantity_wmt=loss,
    )
    return LighterageEvaluation(status, decision, (), None, reasons, None)


def _calculate_alternative_cost(
    cargo: CargoRequest,
    legs: tuple[ShippingLeg, ...],
    service: TransferService,
    transfer_quantity: float,
    transfer_duration_hours: float,
    waiting_decisions: tuple[WaitingDecision, ...],
    currency: str,
    storage_hours: float = 0.0,
    *,
    evaluation_date: date,
    validation_mode: ValidationMode,
) -> tuple[CostBreakdown | None, str | None]:
    for tariff in service.cost_parameters:
        _, reason = _source_eligible(
            tariff.provenance, tariff.verification_status, tariff.source_tag,
            validation_mode, evaluation_date,
        )
        if reason:
            return None, f"Transfer tariff {tariff.cost_code}: {reason}"
    try:
        component_costs = [
            calculate_shipping_leg_cost(
                CargoRequest(
                    request_id=f"{cargo.request_id}:{leg.leg_id}",
                    quantity_tonnes=leg.cargo_quantity_tonnes,
                    commodity=cargo.commodity,
                    weight_basis=leg.weight_basis,
                    moisture_percent=cargo.moisture_percent,
                    required_berth_type=cargo.required_berth_type,
                ),
                leg,
                currency=currency,
            )
            for leg in legs
        ]
        transfer_cargo = _cargo_wmt(cargo, transfer_quantity)
        component_costs.append(
            _transfer_cost(
                transfer_cargo,
                service,
                transfer_quantity,
                transfer_duration_hours,
                storage_hours,
                currency,
            )
        )
        waiting_costs, waiting_errors = _waiting_costs(waiting_decisions, legs)
        if waiting_errors:
            return None, "; ".join(waiting_errors)
        component_costs.extend(waiting_costs)
        return combine_cost_breakdowns(cargo, tuple(component_costs), currency=currency), None
    except (MissingCostDataError, ValueError) as error:
        return None, str(error)


def evaluate_transshipment(
    request: TransshipmentRequest,
) -> TransshipmentEvaluation:
    """Evaluate two explicit legs plus terminal transfer and storage at one hub."""
    first, second = request.legs
    service = request.service
    try:
        quantity = _wmt_quantity(
            request.cargo.quantity_tonnes, request.cargo.weight_basis, request.cargo
        )
    except (MissingRequiredDataError, ValueError) as error:
        return _failed_transshipment(request, FeasibilityStatus.INSUFFICIENT_DATA, (str(error),))
    if service.mode is not HandlingMode.TRANSSHIPMENT:
        return _failed_transshipment(
            request, FeasibilityStatus.UNSUPPORTED, ("Transfer service is not transshipment mode.",)
        )
    if (
        service.origin_port_id != first.origin.port_id
        or service.destination_port_id != second.destination.port_id
        or service.intermediate_port_id != request.intermediate_port_id
        or first.destination.port_id != request.intermediate_port_id
        or second.origin.port_id != request.intermediate_port_id
    ):
        return _failed_transshipment(
            request,
            FeasibilityStatus.UNSUPPORTED,
            ("The two explicit legs do not form the service origin-hub-destination route.",),
        )
    if not math.isclose(
        _wmt_quantity(first.cargo_quantity_tonnes, first.weight_basis, request.cargo),
        quantity,
        rel_tol=1e-10,
        abs_tol=1e-6,
    ) or not math.isclose(
        _wmt_quantity(second.cargo_quantity_tonnes, second.weight_basis, request.cargo),
        quantity,
        rel_tol=1e-10,
        abs_tol=1e-6,
    ):
        return _failed_transshipment(
            request,
            FeasibilityStatus.UNSUPPORTED,
            ("Each shipping leg must explicitly carry the complete cargo quantity.",),
        )
    service_status, service_reasons = _check_transfer_service(
        service,
        HandlingMode.TRANSSHIPMENT,
        request.cargo,
        quantity,
        request.evaluation_date,
        request.validation_mode,
    )
    if service_status is not None:
        return _failed_transshipment(request, service_status, service_reasons)
    transfer_duration = (
        service.delay_hours + quantity / service.throughput_tonnes_per_day * 24
    )
    minimum_onward_departure = first.arrival_at + timedelta(
        hours=(
            first.unloading_duration_hours
            + transfer_duration
            + request.storage_duration_hours
            + second.loading_duration_hours
        )
    )
    if second.departure_at < minimum_onward_departure:
        return _failed_transshipment(
            request,
            FeasibilityStatus.INFEASIBLE,
            ("Second leg departs before unloading, transfer, storage, and reloading can finish.",),
        )
    leg_checks = tuple(
        _evaluate_leg(
            request.cargo,
            leg,
            request.evaluation_date,
            request.validation_mode,
            request.waiting_decisions,
        )
        for leg in request.legs
    )
    status = FeasibilityStatus.FEASIBLE
    reasons: list[str] = []
    for leg_status, leg_reasons in leg_checks:
        status = _combine_status(status, leg_status)
        reasons.extend(leg_reasons)
    loss = quantity * service.loss_percent / 100
    if loss > 1e-8:
        status = _combine_status(status, FeasibilityStatus.INFEASIBLE)
        reasons.append(
            f"Transfer loss leaves a {loss:.6f} WMT shortfall; the requested quantity is not fully delivered."
        )
    cost, cost_error = _calculate_alternative_cost(
        request.cargo,
        request.legs,
        service,
        quantity,
        transfer_duration,
        request.waiting_decisions,
        request.currency,
        request.storage_duration_hours,
        evaluation_date=request.evaluation_date, validation_mode=request.validation_mode,
    )
    if cost_error:
        status = _combine_status(status, FeasibilityStatus.INSUFFICIENT_DATA)
        reasons.append(cost_error)
    decision = TransshipmentDecision(
        service_id=service.service_id,
        intermediate_port_id=request.intermediate_port_id,
        leg_ids=tuple(leg.leg_id for leg in request.legs),
        cargo_quantity_tonnes=request.cargo.quantity_tonnes,
        delivered_quantity_tonnes=request.cargo.quantity_tonnes - (
            request.cargo.quantity_tonnes * service.loss_percent / 100
        ),
        weight_basis=request.cargo.weight_basis,
        transfer_duration_hours=transfer_duration,
        storage_duration_hours=request.storage_duration_hours,
        feasibility_status=status,
        cost_breakdown=cost,
        cost_error=cost_error,
        rejection_reasons=tuple(dict.fromkeys(reasons)),
        provenance=(service.provenance,),
        loss_quantity_tonnes=request.cargo.quantity_tonnes - (
            request.cargo.quantity_tonnes * (1 - service.loss_percent / 100)
        ),
    )
    return TransshipmentEvaluation(
        status, decision, request.legs, cost, decision.rejection_reasons, cost_error
    )


def _failed_transshipment(
    request: TransshipmentRequest,
    status: FeasibilityStatus,
    reasons: tuple[str, ...],
) -> TransshipmentEvaluation:
    quantity = request.cargo.quantity_tonnes
    decision = TransshipmentDecision(
        service_id=request.service.service_id,
        intermediate_port_id=request.intermediate_port_id,
        leg_ids=tuple(leg.leg_id for leg in request.legs),
        cargo_quantity_tonnes=quantity,
        delivered_quantity_tonnes=quantity,
        weight_basis=request.cargo.weight_basis,
        transfer_duration_hours=0.0,
        storage_duration_hours=request.storage_duration_hours,
        feasibility_status=status,
        cost_breakdown=None,
        cost_error=None,
        rejection_reasons=reasons,
        provenance=(request.service.provenance,),
    )
    return TransshipmentEvaluation(status, decision, request.legs, None, reasons, None)
