"""Evaluate source-backed tide slots, waiting time, deadlines, and explicit time costs."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
from zoneinfo import ZoneInfo

from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.optimization.cost_and_uncertainty.cost_calculator import (
    MissingCostDataError,
    calculate_scoped_cost_breakdown,
)
from sprint3.optimization.cargo_request.schemas import (
    ArrivalWindow,
    CargoRequest,
    CostBreakdown,
    CostParameters,
    DraftLimitKind,
    FeasibilityStatus,
    PortConstraint,
    TideSlotCandidate,
    TideWindow,
    ValidationMode,
    VesselSpec,
    WaitingDecision,
)


@dataclass(frozen=True)
class TideOptimizationRequest:
    cargo: CargoRequest
    vessel: VesselSpec
    port: PortConstraint
    arrival_window: ArrivalWindow
    estimated_arrival_at: datetime
    tide_slots: tuple[TideSlotCandidate, ...]
    evaluation_date: date
    validation_mode: ValidationMode
    delivery_deadline: datetime
    currency: str
    waiting_rate: CostParameters | None
    demurrage_rate: CostParameters | None
    laytime_hours: float | None
    counted_hours_before_waiting: float | None
    waiting_counts_toward_laytime: bool | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "tide_slots", tuple(self.tide_slots))
        if not self.tide_slots:
            raise ValueError("At least one explicitly sourced tide slot is required.")
        if not isinstance(self.evaluation_date, date) or isinstance(
            self.evaluation_date, datetime
        ):
            raise ValueError("evaluation_date must be a date.")
        if not isinstance(self.validation_mode, ValidationMode):
            object.__setattr__(
                self, "validation_mode", ValidationMode(self.validation_mode)
            )
        if not isinstance(self.currency, str) or len(self.currency) != 3:
            raise ValueError("currency must be a three-letter code.")
        zone = ZoneInfo(self.arrival_window.time_zone)
        for field_name in ("estimated_arrival_at", "delivery_deadline"):
            value = getattr(self, field_name)
            if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"{field_name} must be a timezone-aware datetime.")
            if value.astimezone(zone).utcoffset() != value.utcoffset():
                raise ValueError(f"{field_name} must use {self.arrival_window.time_zone}.")
        if any(slot.time_zone != self.arrival_window.time_zone for slot in self.tide_slots):
            raise ValueError("arrival window and tide slots must use the same IANA timezone.")
        if self.delivery_deadline < self.arrival_window.earliest_arrival_at:
            raise ValueError("delivery_deadline precedes the requested arrival window.")
        for field_name in ("laytime_hours", "counted_hours_before_waiting"):
            value = getattr(self, field_name)
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"{field_name} must be numeric.")
                if not math.isfinite(value) or value < 0:
                    raise ValueError(f"{field_name} must be finite and nonnegative.")
        if self.waiting_counts_toward_laytime is not None and not isinstance(
            self.waiting_counts_toward_laytime, bool
        ):
            raise ValueError("waiting_counts_toward_laytime must be true, false, or missing.")


def _decision(
    request: TideOptimizationRequest,
    slot: TideSlotCandidate,
    *,
    status: FeasibilityStatus,
    entry_at: datetime | None = None,
    transit_complete_at: datetime | None = None,
    delivery_at: datetime | None = None,
    waiting_hours: float | None = None,
    cost: CostBreakdown | None = None,
    cost_error: str | None = None,
    reasons: tuple[str, ...] = (),
) -> WaitingDecision:
    berth_id = request.port.berth.berth_id if request.port.berth else None
    return WaitingDecision(
        option_id=f"{request.vessel.vessel_id}:{request.port.port_id}:{slot.slot_id}",
        vessel_id=request.vessel.vessel_id,
        port_id=request.port.port_id,
        berth_id=berth_id,
        tide_slot=slot,
        arrival_window=request.arrival_window,
        estimated_arrival_at=request.estimated_arrival_at,
        delivery_deadline=request.delivery_deadline,
        entry_at=entry_at,
        transit_complete_at=transit_complete_at,
        delivery_at=delivery_at,
        waiting_hours=waiting_hours,
        laytime_hours=request.laytime_hours,
        counted_hours_before_waiting=request.counted_hours_before_waiting,
        waiting_counts_toward_laytime=request.waiting_counts_toward_laytime,
        waiting_rate=request.waiting_rate,
        demurrage_rate=request.demurrage_rate,
        feasibility_status=status,
        cost_breakdown=cost,
        cost_error=cost_error,
        rejection_reasons=reasons,
        provenance=(slot.window.provenance, request.port.provenance, request.vessel.provenance),
    )


def _cost_component(
    request: TideOptimizationRequest,
    waiting_hours: float,
    slot_id: str,
) -> tuple[CostBreakdown | None, str | None]:
    waiting_days = waiting_hours / 24
    if (
        request.laytime_hours is None
        or request.counted_hours_before_waiting is None
        or request.waiting_counts_toward_laytime is None
    ):
        return None, "Contractual laytime, counted time, or waiting-count policy is missing."

    counted_hours = request.counted_hours_before_waiting
    if request.waiting_counts_toward_laytime:
        counted_hours += waiting_hours
    demurrage_days = max(0.0, counted_hours - request.laytime_hours) / 24

    charges: list[CostParameters] = []
    quantities: dict[str, float] = {}
    if waiting_days > 0:
        if request.waiting_rate is None:
            return None, "Waiting time is positive but the explicit waiting rate is missing."
        if request.waiting_rate.cost_code != "waiting" or request.waiting_rate.unit_basis != f"{request.currency}/day":
            return None, "Waiting rate must use cost_code='waiting' and the requested currency/day."
        charges.append(request.waiting_rate)
        quantities["waiting"] = waiting_days
    if demurrage_days > 0:
        if request.demurrage_rate is None:
            return None, "Demurrage is positive but the explicit demurrage rate is missing."
        if request.demurrage_rate.cost_code != "demurrage" or request.demurrage_rate.unit_basis != f"{request.currency}/day":
            return None, "Demurrage rate must use cost_code='demurrage' and the requested currency/day."
        charges.append(request.demurrage_rate)
        quantities["demurrage"] = demurrage_days
    if not charges:
        if (
            request.cargo.weight_basis.value == "WMT"
            and request.cargo.moisture_percent is None
        ):
            return None, "Cargo moisture is required to record the dry-tonne quantity."
        return (
            CostBreakdown(
                lines=(),
                total_amount=0.0,
                currency=request.currency,
                original_quantity_tonnes=request.cargo.quantity_tonnes,
                original_quantity_basis=request.cargo.weight_basis,
                wet_quantity_tonnes=(
                    request.cargo.quantity_tonnes
                    if request.cargo.weight_basis.value == "WMT"
                    else None
                ),
                dry_quantity_tonnes=(
                    request.cargo.quantity_tonnes
                    if request.cargo.weight_basis.value == "DMT"
                    else request.cargo.quantity_tonnes
                    * (1 - request.cargo.moisture_percent / 100)
                ),
                moisture_percent=request.cargo.moisture_percent,
            ),
            None,
        )
    try:
        return (
            calculate_scoped_cost_breakdown(
                request.cargo,
                tuple(charges),
                quantities=quantities,
                currency=request.currency,
                scope_id=(
                    f"tide_wait:{request.vessel.vessel_id}:"
                    f"{request.port.port_id}:{slot_id}"
                ),
            ),
            None,
        )
    except (MissingCostDataError, ValueError) as error:
        return None, str(error)


def evaluate_tide_slots(
    request: TideOptimizationRequest,
) -> tuple[WaitingDecision, ...]:
    """Return one auditable entry/wait decision per candidate tide slot."""
    arrival = request.estimated_arrival_at
    arrival_window = request.arrival_window
    if not (
        arrival_window.earliest_arrival_at <= arrival <= arrival_window.latest_arrival_at
    ):
        return tuple(
            _decision(
                request,
                slot,
                status=FeasibilityStatus.INFEASIBLE,
                reasons=("Estimated vessel arrival is outside the supplied arrival window.",),
            )
            for slot in request.tide_slots
        )

    decisions: list[WaitingDecision] = []
    for slot in request.tide_slots:
        if slot.window.port_id != request.port.port_id:
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.UNSUPPORTED,
                    reasons=("Tide slot belongs to a different port.",),
                )
            )
            continue
        if (
            slot.window.berth_id is not None
            and request.port.berth is not None
            and slot.window.berth_id != request.port.berth.berth_id
        ):
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.UNSUPPORTED,
                    reasons=("Tide slot belongs to a different berth.",),
                )
            )
            continue
        if slot.draft_limit_kind is None:
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.INSUFFICIENT_DATA,
                    reasons=("The source definition of the draft limit is missing.",),
                )
            )
            continue
        if slot.draft_limit_kind is DraftLimitKind.TIDE_HEIGHT:
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.UNSUPPORTED,
                    reasons=(
                        "Tide height cannot be treated as allowable vessel draft without a sourced conversion.",
                    ),
                )
            )
            continue
        if slot.under_keel_clearance_included is None:
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.INSUFFICIENT_DATA,
                    reasons=("Whether the draft limit includes UKC is not stated.",),
                )
            )
            continue
        if (
            slot.draft_limit_kind is DraftLimitKind.ALLOWABLE_DRAFT
            and slot.under_keel_clearance_included is False
        ):
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.INSUFFICIENT_DATA,
                    reasons=(
                        "A source allowable-draft limit excluding UKC needs an explicit UKC adjustment.",
                    ),
                )
            )
            continue
        effective_draft = slot.effective_allowable_draft_m()
        if effective_draft is None:
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.INSUFFICIENT_DATA,
                    reasons=("A source-backed effective allowable draft cannot be derived.",),
                )
            )
            continue

        transit_hours = slot.transit_duration_hours
        handling_hours = slot.handling_duration_hours
        if transit_hours is None or handling_hours is None:
            missing = tuple(
                name
                for name, value in (
                    ("transit_duration_hours", transit_hours),
                    ("handling_duration_hours", handling_hours),
                )
                if value is None
            )
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.INSUFFICIENT_DATA,
                    reasons=(f"Missing tide transit or handling duration: {', '.join(missing)}.",),
                )
            )
            continue
        if arrival > slot.window.ends_at:
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.INFEASIBLE,
                    reasons=("Vessel arrives after the tide entry window has closed.",),
                )
            )
            continue
        entry_at = max(arrival, slot.window.starts_at)
        transit_complete_at = entry_at + timedelta(hours=transit_hours)
        if transit_complete_at > slot.window.ends_at:
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.INFEASIBLE,
                    entry_at=entry_at,
                    transit_complete_at=transit_complete_at,
                    reasons=("Vessel transit duration does not fit inside the selected tide window.",),
                )
            )
            continue
        delivery_at = transit_complete_at + timedelta(hours=handling_hours)
        waiting_hours = max(0.0, (entry_at - arrival).total_seconds() / 3600)
        if delivery_at > request.delivery_deadline:
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=FeasibilityStatus.INFEASIBLE,
                    entry_at=entry_at,
                    transit_complete_at=transit_complete_at,
                    delivery_at=delivery_at,
                    waiting_hours=waiting_hours,
                    reasons=("Tide waiting, transit, and handling exceed the delivery deadline.",),
                )
            )
            continue

        adjusted_window: TideWindow = slot.window
        adjusted_window = TideWindow(
            window_id=slot.window.window_id,
            port_id=slot.window.port_id,
            starts_at=slot.window.starts_at,
            ends_at=slot.window.ends_at,
            tide_type=slot.window.tide_type,
            allowable_draft_m=effective_draft,
            datum=slot.window.datum,
            provenance=slot.window.provenance,
            verification_status=slot.window.verification_status,
            source_tag=slot.window.source_tag,
            berth_id=slot.window.berth_id,
        )
        evaluation = evaluate_candidate_feasibility(
            request.cargo,
            (request.vessel,),
            (request.port,),
            evaluation_date=slot.window.starts_at.date(),
            validation_mode=request.validation_mode,
            tide_windows=(adjusted_window,),
        )[0]
        if evaluation.status is not FeasibilityStatus.FEASIBLE:
            reasons = tuple(
                detail.rejection_reason
                for detail in evaluation.constraints
                if detail.status is not FeasibilityStatus.FEASIBLE
                and detail.rejection_reason
            )
            decisions.append(
                _decision(
                    request,
                    slot,
                    status=evaluation.status,
                    entry_at=entry_at,
                    transit_complete_at=transit_complete_at,
                    delivery_at=delivery_at,
                    waiting_hours=waiting_hours,
                    reasons=reasons or ("Physical vessel-port feasibility failed.",),
                )
            )
            continue
        cost, cost_error = _cost_component(request, waiting_hours, slot.slot_id)
        decisions.append(
            _decision(
                request,
                slot,
                status=FeasibilityStatus.FEASIBLE,
                entry_at=entry_at,
                transit_complete_at=transit_complete_at,
                delivery_at=delivery_at,
                waiting_hours=waiting_hours,
                cost=cost,
                cost_error=cost_error,
            )
        )
    return tuple(decisions)
