"""Synthetic, isolated Phase 5 fixtures; no production maritime data."""

from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sprint3.optimization.reference_data.config import load_port_constraints, load_vessel_specs
from sprint3.optimization.cost_and_uncertainty.cost_calculator import (
    calculate_scoped_cost_breakdown,
    calculate_shipping_leg_cost,
    combine_cost_breakdowns,
)
from sprint3.optimization.cargo_request.schemas import (
    ArrivalWindow,
    CargoAllocation,
    CargoRequest,
    CostParameters,
    DataClassification,
    DataStatus,
    DraftLimitKind,
    FeasibilityStatus,
    HandlingMode,
    MultiLegTransportationPlan,
    PortConstraint,
    Provenance,
    ShippingLeg,
    TideSlotCandidate,
    TideWindow,
    TransportationOptimizationInput,
    TransferService,
    ValidationMode,
    VesselSpec,
    WaitingDecision,
    WeightBasis,
)
from sprint3.optimization.transportation_alternatives.tide_optimizer import TideOptimizationRequest, evaluate_tide_slots
from sprint3.optimization.physical_feasibility.vessel_intake import maximum_cargo_intake


FIXTURE_DIR = Path(__file__).parent / "fixtures"
EVALUATION_DATE = date(2026, 12, 5)
TZ = ZoneInfo("Asia/Kolkata")
SYNTHETIC_PROVENANCE = Provenance(
    "isolated Phase 5 synthetic test input",
    DataStatus.ASSUMED,
    effective_from=date(2026, 1, 1),
    effective_to=date(2027, 12, 31),
)
_DEFAULT = object()


def vessel(vessel_class: str) -> VesselSpec:
    return next(
        item
        for item in load_vessel_specs(FIXTURE_DIR / "vessel_specs.toml")
        if item.vessel_class == vessel_class
    )


def port(port_name: str) -> PortConstraint:
    return next(
        item
        for item in load_port_constraints(FIXTURE_DIR / "port_berth_constraints.toml")
        if item.port_name == port_name
    )


def cargo(quantity: float = 10_000, basis: WeightBasis = WeightBasis.WMT) -> CargoRequest:
    return CargoRequest(
        request_id="phase5-synthetic-cargo",
        quantity_tonnes=quantity,
        commodity="coking_coal",
        weight_basis=basis,
        moisture_percent=10.0,
    )


def rate(
    code: str,
    amount: float,
    unit: str,
    basis: WeightBasis | None = None,
) -> CostParameters:
    return CostParameters(
        cost_code=code,
        amount=amount,
        currency="USD",
        unit_basis=unit,
        provenance=SYNTHETIC_PROVENANCE,
        verification_status="synthetic_test_only",
        source_tag="synthetic",
        quantity_basis=basis,
    )


def leg_costs() -> tuple[CostParameters, ...]:
    return (
        rate("freight", 80.0, "USD/DMT"),
        rate("port_charge", 100.0, "USD/call"),
        rate("handling", 1.0, "USD/DMT", WeightBasis.DMT),
    )


def tide_slot(
    *,
    slot_id: str = "synthetic-haldia-neap-01",
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
    allowable_draft_m: float | None = 7.8,
    status: DataStatus = DataStatus.ASSUMED,
    effective_to: date = date(2027, 12, 31),
    draft_limit_kind: DraftLimitKind | None = DraftLimitKind.ALLOWABLE_DRAFT,
    ukc_included: bool | None = True,
    transit_hours: float | None = 1.0,
    handling_hours: float | None = 2.0,
    source_depth_m: float | None = None,
    required_ukc_m: float | None = None,
) -> TideSlotCandidate:
    start = starts_at or datetime(2026, 12, 5, 6, 0, tzinfo=TZ)
    end = ends_at or datetime(2026, 12, 5, 10, 0, tzinfo=TZ)
    provenance = replace(SYNTHETIC_PROVENANCE, effective_to=effective_to)
    window = TideWindow(
        window_id=slot_id,
        port_id="synthetic-haldia",
        berth_id="synthetic-haldia-coal",
        starts_at=start,
        ends_at=end,
        tide_type="neap",
        allowable_draft_m=allowable_draft_m,
        datum="synthetic test datum",
        provenance=provenance,
        verification_status="synthetic_test_only",
        source_tag="synthetic",
    )
    return TideSlotCandidate(
        slot_id=slot_id,
        window=window,
        time_zone="Asia/Kolkata",
        draft_limit_kind=draft_limit_kind,
        under_keel_clearance_included=ukc_included,
        transit_duration_hours=transit_hours,
        handling_duration_hours=handling_hours,
        source_depth_m=source_depth_m,
        required_ukc_m=required_ukc_m,
    )


def waiting_decision(
    selected_vessel: VesselSpec,
    selected_cargo: CargoRequest,
    *,
    selected_slot: TideSlotCandidate | None = None,
    arrival_hour: int = 4,
    laytime_hours: float = 1.0,
    counted_hours_before_waiting: float = 0.0,
    waiting_counts_toward_laytime: bool = True,
    waiting_rate: CostParameters | None | object = _DEFAULT,
    demurrage_rate: CostParameters | None | object = _DEFAULT,
    delivery_deadline: datetime | None = None,
    estimated_arrival_at: datetime | None = None,
):
    slot = selected_slot or tide_slot()
    estimated_arrival = estimated_arrival_at or datetime(
        slot.window.starts_at.year,
        slot.window.starts_at.month,
        slot.window.starts_at.day,
        arrival_hour,
        0,
        tzinfo=TZ,
    )
    if estimated_arrival.date() < slot.window.starts_at.date():
        earliest = estimated_arrival - timedelta(hours=1)
        latest = estimated_arrival + timedelta(hours=1)
    else:
        earliest = datetime.combine(estimated_arrival.date(), time(0), tzinfo=TZ)
        latest = slot.window.starts_at + timedelta(hours=3)
    arrival_window = ArrivalWindow(
        earliest_arrival_at=earliest,
        latest_arrival_at=latest,
        time_zone="Asia/Kolkata",
    )
    result = evaluate_tide_slots(
        TideOptimizationRequest(
            cargo=selected_cargo,
            vessel=selected_vessel,
            port=port("Haldia"),
            arrival_window=arrival_window,
            estimated_arrival_at=estimated_arrival,
            tide_slots=(slot,),
            evaluation_date=estimated_arrival.date(),
            validation_mode=ValidationMode.DEVELOPMENT,
            delivery_deadline=delivery_deadline or (
                slot.window.ends_at + timedelta(hours=2)
            ),
            currency="USD",
            waiting_rate=(
                rate("waiting", 24.0, "USD/day")
                if waiting_rate is _DEFAULT
                else waiting_rate
            ),
            demurrage_rate=(
                rate("demurrage", 240.0, "USD/day")
                if demurrage_rate is _DEFAULT
                else demurrage_rate
            ),
            laytime_hours=laytime_hours,
            counted_hours_before_waiting=counted_hours_before_waiting,
            waiting_counts_toward_laytime=waiting_counts_toward_laytime,
        )
    )
    return result[0]


def shipping_leg(
    leg_id: str,
    selected_vessel: VesselSpec,
    origin: PortConstraint,
    destination: PortConstraint,
    quantity: float,
    *,
    basis: WeightBasis = WeightBasis.WMT,
    origin_tide_slot: TideSlotCandidate | None = None,
    destination_tide_slot: TideSlotCandidate | None = None,
    cost_parameters: tuple[CostParameters, ...] | None = None,
) -> ShippingLeg:
    arrival_at = (
        destination_tide_slot.window.starts_at - timedelta(hours=2)
        if destination_tide_slot is not None
        else datetime(2026, 12, 5, 9, 0, tzinfo=TZ)
    )
    return ShippingLeg(
        leg_id=leg_id,
        origin=origin,
        destination=destination,
        vessel=selected_vessel,
        cargo_quantity_tonnes=quantity,
        weight_basis=basis,
        departure_at=datetime(2026, 12, 4, 10, 0, tzinfo=TZ),
        arrival_at=arrival_at,
        time_zone="Asia/Kolkata",
        loading_duration_hours=4.0,
        unloading_duration_hours=2.0,
        cost_parameters=cost_parameters or leg_costs(),
        cost_quantities={"port_charge": 1.0},
        origin_tide_slot=origin_tide_slot,
        destination_tide_slot=destination_tide_slot,
    )


def lighterage_service(
    *,
    capacity: float | None = 20_000,
    throughput: float | None = 10_000,
    loss_percent: float | None = 0.0,
    delay_hours: float | None = 6.0,
    available: bool | None = True,
    cost_parameters: tuple[CostParameters, ...] | None = None,
) -> TransferService:
    return TransferService(
        service_id="synthetic-sandheads-lighterage",
        mode=HandlingMode.LIGHTERAGE,
        location_id="synthetic-sandheads",
        origin_port_id="synthetic-paradip",
        destination_port_id="synthetic-haldia",
        capacity_tonnes=capacity,
        throughput_tonnes_per_day=throughput,
        loss_percent=loss_percent,
        delay_hours=delay_hours,
        available=available,
        allowed_commodities=frozenset({"coking_coal", "thermal_coal"}),
        cost_parameters=cost_parameters or (rate("lighterage", 3.0, "USD/WMT"),),
        provenance=SYNTHETIC_PROVENANCE,
        verification_status="synthetic_test_only",
        source_tag="synthetic",
    )


def transshipment_service(
    *,
    capacity: float | None = 20_000,
    throughput: float | None = 5_000,
    loss_percent: float | None = 0.0,
    delay_hours: float | None = 6.0,
    cost_parameters: tuple[CostParameters, ...] | None = None,
) -> TransferService:
    return TransferService(
        service_id="synthetic-dhamra-transshipment",
        mode=HandlingMode.TRANSSHIPMENT,
        location_id="synthetic-dhamra",
        origin_port_id="synthetic-paradip",
        destination_port_id="synthetic-haldia",
        capacity_tonnes=capacity,
        throughput_tonnes_per_day=throughput,
        loss_percent=loss_percent,
        delay_hours=delay_hours,
        available=True,
        allowed_commodities=frozenset({"coking_coal"}),
        cost_parameters=cost_parameters or (
            rate("transshipment", 3.0, "USD/WMT"),
            rate("storage", 10.0, "USD/day"),
        ),
        provenance=SYNTHETIC_PROVENANCE,
        verification_status="synthetic_test_only",
        source_tag="synthetic",
        intermediate_port_id="synthetic-dhamra",
    )


def make_lighterage_request(
    *,
    loss_percent: float = 0.0,
    service: TransferService | None = None,
    cargo_quantity: float = 10_000,
    onward_destination: PortConstraint | None = None,
    allowable_draft_m: float = 7.8,
):
    selected_cargo = cargo(cargo_quantity)
    panamax = vessel("Panamax")
    handymax = vessel("Handymax")
    origin = port("Paradip")
    destination = port("Haldia")
    slot = tide_slot(allowable_draft_m=allowable_draft_m)
    intake = maximum_cargo_intake(panamax, allowable_draft_m)
    retained = min(selected_cargo.quantity_tonnes, intake.maximum_cargo_tonnes)
    excess = selected_cargo.quantity_tonnes - retained
    delivered_lightered = excess * (1 - loss_percent / 100)
    mother = shipping_leg(
        "mother-leg",
        panamax,
        origin,
        destination,
        retained,
        destination_tide_slot=slot,
    )
    lightered = shipping_leg(
        "lightered-leg",
        handymax,
        origin,
        onward_destination or destination,
        max(delivered_lightered, 1.0),
        destination_tide_slot=slot,
    )
    waits = (waiting_decision(panamax, cargo(retained), selected_slot=slot),)
    if excess > 0:
        waits += (waiting_decision(handymax, cargo(excess), selected_slot=slot),)
    from sprint3.optimization.transportation_alternatives.transfer_optimizer import LighterageRequest

    return LighterageRequest(
        cargo=selected_cargo,
        loading_port=origin,
        destination_port=destination,
        mother_leg=mother,
        lightered_cargo_leg=lightered,
        service=service or lighterage_service(loss_percent=loss_percent),
        allowable_draft_m=allowable_draft_m,
        evaluation_date=EVALUATION_DATE,
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
        waiting_decisions=waits,
    )


def make_lighterage_evaluation(**kwargs):
    from sprint3.optimization.transportation_alternatives.transfer_optimizer import evaluate_lighterage

    return evaluate_lighterage(make_lighterage_request(**kwargs))


def direct_plan(
    selected_cargo: CargoRequest | None = None,
    *,
    candidate_id: str = "direct",
    freight_rate: float = 80.0,
    selected_vessel: VesselSpec | None = None,
    selected_slot: TideSlotCandidate | None = None,
) -> MultiLegTransportationPlan:
    selected_cargo = selected_cargo or cargo()
    selected_vessel = selected_vessel or vessel("Handymax")
    destination = port("Haldia")
    slot = selected_slot or tide_slot()
    waiting = waiting_decision(selected_vessel, selected_cargo, selected_slot=slot)
    leg = shipping_leg(
        "direct-leg",
        selected_vessel,
        port("Paradip"),
        destination,
        selected_cargo.quantity_tonnes,
        basis=selected_cargo.weight_basis,
        destination_tide_slot=slot,
        cost_parameters=(
            rate("freight", freight_rate, "USD/DMT"),
            rate("port_charge", 100.0, "USD/call"),
            rate("handling", 1.0, "USD/DMT", WeightBasis.DMT),
        ),
    )
    breakdown = combine_cost_breakdowns(
        selected_cargo,
        (
            calculate_shipping_leg_cost(selected_cargo, leg),
            waiting.cost_breakdown,
        ),
    )
    return MultiLegTransportationPlan(
        candidate_id=candidate_id,
        mode=HandlingMode.DIRECT,
        cargo=selected_cargo,
        legs=(leg,),
        allocation=CargoAllocation(
            selected_cargo.request_id,
            selected_cargo.weight_basis,
            selected_cargo.quantity_tonnes,
            selected_cargo.quantity_tonnes,
            0.0,
            selected_cargo.quantity_tonnes,
        ),
        cost_breakdown=breakdown,
        feasibility_status=FeasibilityStatus.FEASIBLE,
        rejection_reasons=(),
        cost_error=None,
        classification=DataClassification.SYNTHETIC,
        waiting_decisions=(waiting,),
    )


def lighterage_plan(
    *,
    candidate_id: str = "lighterage",
    loss_percent: float = 0.0,
    service: TransferService | None = None,
    allowable_draft_m: float = 7.8,
) -> MultiLegTransportationPlan:
    request = make_lighterage_request(
        loss_percent=loss_percent, service=service, allowable_draft_m=allowable_draft_m,
    )
    from sprint3.optimization.transportation_alternatives.transfer_optimizer import evaluate_lighterage

    evaluation = evaluate_lighterage(request)
    decision = evaluation.decision
    selected_cargo = cargo()
    if evaluation.cost_breakdown is None:
        raise ValueError(evaluation.cost_error or "Synthetic lighterage costs are incomplete.")
    return MultiLegTransportationPlan(
        candidate_id=candidate_id,
        mode=HandlingMode.LIGHTERAGE,
        cargo=selected_cargo,
        legs=evaluation.legs,
        allocation=CargoAllocation(
            request_id=selected_cargo.request_id,
            weight_basis=selected_cargo.weight_basis,
            requested_quantity_tonnes=selected_cargo.quantity_tonnes,
            retained_quantity_tonnes=decision.retained_quantity_wmt,
            transferred_quantity_tonnes=decision.lightered_quantity_wmt,
            delivered_quantity_tonnes=decision.delivered_quantity_wmt,
            loss_quantity_tonnes=decision.loss_quantity_wmt,
        ),
        cost_breakdown=evaluation.cost_breakdown,
        feasibility_status=evaluation.status,
        rejection_reasons=evaluation.reasons,
        cost_error=evaluation.cost_error,
        classification=DataClassification.SYNTHETIC,
        transfer_service=request.service,
        waiting_decisions=request.waiting_decisions,
        lighterage_decision=decision,
    )


def transshipment_plan(
    *,
    candidate_id: str = "transshipment",
    loss_percent: float = 0.0,
    storage_hours: float = 24.0,
    service: TransferService | None = None,
) -> MultiLegTransportationPlan:
    from sprint3.optimization.transportation_alternatives.transfer_optimizer import (
        TransshipmentRequest,
        evaluate_transshipment,
    )

    selected_cargo = cargo()
    paradip = port("Paradip")
    dhamra = port("Dhamra")
    destination = port("Haldia")
    first = shipping_leg(
        "first-coastal-leg",
        vessel("Handymax"),
        paradip,
        dhamra,
        selected_cargo.quantity_tonnes,
    )
    service = service or transshipment_service(loss_percent=loss_percent)
    transfer_hours = service.delay_hours + (
        selected_cargo.quantity_tonnes / service.throughput_tonnes_per_day * 24
    )
    second_template = shipping_leg(
        "second-coastal-leg",
        vessel("Supramax"),
        dhamra,
        destination,
        selected_cargo.quantity_tonnes,
    )
    second_departure = first.arrival_at + timedelta(
        hours=(
            first.unloading_duration_hours
            + transfer_hours
            + storage_hours
            + second_template.loading_duration_hours
        )
    )
    second_arrival = second_departure + timedelta(days=1)
    slot_start = datetime.combine(
        second_arrival.date() + timedelta(days=1), time(6), tzinfo=TZ
    )
    slot = tide_slot(
        slot_id="synthetic-haldia-transshipment-slot",
        starts_at=slot_start,
        ends_at=slot_start + timedelta(hours=4),
    )
    second = replace(
        second_template,
        departure_at=second_departure,
        arrival_at=second_arrival,
        destination_tide_slot=slot,
    )
    waiting = waiting_decision(
        vessel("Supramax"),
        selected_cargo,
        selected_slot=slot,
        estimated_arrival_at=second_arrival,
    )
    evaluation = evaluate_transshipment(
        TransshipmentRequest(
            cargo=selected_cargo,
            service=service,
            legs=(first, second),
            intermediate_port_id="synthetic-dhamra",
            evaluation_date=EVALUATION_DATE,
            validation_mode=ValidationMode.DEVELOPMENT,
            currency="USD",
            storage_duration_hours=storage_hours,
            waiting_decisions=(waiting,),
        )
    )
    if evaluation.cost_breakdown is None:
        raise ValueError(evaluation.cost_error or "Synthetic transshipment costs are incomplete.")
    loss = selected_cargo.quantity_tonnes * loss_percent / 100
    return MultiLegTransportationPlan(
        candidate_id=candidate_id,
        mode=HandlingMode.TRANSSHIPMENT,
        cargo=selected_cargo,
        legs=evaluation.legs,
        allocation=CargoAllocation(
            request_id=selected_cargo.request_id,
            weight_basis=selected_cargo.weight_basis,
            requested_quantity_tonnes=selected_cargo.quantity_tonnes,
            retained_quantity_tonnes=0.0,
            transferred_quantity_tonnes=selected_cargo.quantity_tonnes,
            delivered_quantity_tonnes=selected_cargo.quantity_tonnes - loss,
            loss_quantity_tonnes=loss,
        ),
        cost_breakdown=evaluation.cost_breakdown,
        feasibility_status=evaluation.status,
        rejection_reasons=evaluation.reasons,
        cost_error=evaluation.cost_error,
        classification=DataClassification.SYNTHETIC,
        transfer_service=service,
        waiting_decisions=(waiting,),
        transshipment_decision=evaluation.decision,
    )


def transportation_request(*plans) -> TransportationOptimizationInput:
    return TransportationOptimizationInput(
        cargo=plans[0].cargo,
        candidate_plans=tuple(plans),
        evaluation_date=EVALUATION_DATE,
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
