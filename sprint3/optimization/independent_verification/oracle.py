"""Independent exhaustive checker for bounded deterministic direct-shipping cases."""

from dataclasses import dataclass
from datetime import date, timedelta
import math

from sprint3.optimization.cargo_request.schemas import (
    BerthSpec,
    CandidatePlan,
    CargoRequest,
    CostLine,
    CostParameters,
    DataStatus,
    DataClassification,
    DeterministicOptimizationInput,
    DraftLimitKind,
    FeasibilityStatus,
    HandlingMode,
    MultiLegTransportationPlan,
    OptimizationResult,
    PortConstraint,
    Provenance,
    SolverStatus,
    TransportationOptimizationInput,
    TransportationOptimizationResult,
    TideWindow,
    TideSlotCandidate,
    TransferService,
    ValidationMode,
    VesselSpec,
    WeightBasis,
    CalibratedForecast,
)

ReferenceRecord = VesselSpec | PortConstraint | BerthSpec | TideWindow | CostParameters


@dataclass(frozen=True)
class OracleCostLine:
    cost_code: str
    quantity: float
    rate: float
    rate_unit: str
    amount: float
    scope_id: str | None = None


@dataclass(frozen=True)
class OracleCandidateEvaluation:
    candidate_id: str
    feasibility: FeasibilityStatus
    objective_amount: float | None
    cost_lines: tuple[OracleCostLine, ...]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class BruteForceResult:
    status: SolverStatus
    objective_value: float | None
    feasible_candidate_ids: tuple[str, ...]
    optimal_candidate_ids: tuple[str, ...]
    candidate_evaluations: tuple[OracleCandidateEvaluation, ...]


@dataclass(frozen=True)
class OracleComparison:
    verified: bool
    mismatches: tuple[str, ...]
    oracle_result: BruteForceResult


def _candidate_key(plan: CandidatePlan) -> str:
    return "|".join(
        (
            plan.vessel.vessel_id,
            plan.port.port_id,
            plan.port.berth.berth_id if plan.port.berth else "no-berth",
            plan.tide_window.window_id if plan.tide_window else "no-tide",
            "direct",
        )
    )


def _source_reason(
    record: ReferenceRecord,
    request: DeterministicOptimizationInput,
) -> str | None:
    provenance = record.provenance
    verified = (
        provenance.data_status is DataStatus.VERIFIED
        and record.verification_status == "verified"
        and record.source_tag == "verified"
    )
    synthetic = (
        provenance.data_status is DataStatus.ASSUMED
        and record.verification_status.startswith("synthetic_")
        and record.source_tag == "synthetic"
    )
    if request.validation_mode is ValidationMode.OPERATIONAL:
        if not verified:
            return "Operational evaluation requires verified source records."
        if provenance.effective_from is None or provenance.effective_to is None:
            return "Operational source record lacks effective dates."
    elif not (verified or synthetic):
        return "Development evaluation rejects this source classification."
    if (
        provenance.effective_from is not None
        and request.evaluation_date < provenance.effective_from
    ) or (
        provenance.effective_to is not None
        and request.evaluation_date > provenance.effective_to
    ):
        return "Source record is not effective on evaluation_date."
    return None


def _candidate_records(plan: CandidatePlan) -> tuple[ReferenceRecord, ...]:
    records: list[ReferenceRecord] = [plan.vessel, plan.port]
    if plan.port.berth is not None:
        records.append(plan.port.berth)
    if plan.tide_window is not None:
        records.append(plan.tide_window)
    if plan.cost_input is not None:
        records.extend(plan.cost_input.charges)
    return tuple(records)


def _weight_quantity(plan: CandidatePlan, target: WeightBasis) -> float:
    cargo = plan.cargo
    if cargo.weight_basis is target:
        return cargo.quantity_tonnes
    if cargo.moisture_percent is None:
        raise ValueError("moisture_percent is required for WMT/DMT conversion.")
    dry_fraction = 1.0 - cargo.moisture_percent / 100.0
    if dry_fraction <= 0:
        raise ValueError("moisture_percent leaves no dry cargo mass.")
    if cargo.weight_basis is WeightBasis.WMT:
        return cargo.quantity_tonnes * dry_fraction
    return cargo.quantity_tonnes / dry_fraction


def _check_physical(
    plan: CandidatePlan,
    request: DeterministicOptimizationInput,
) -> tuple[FeasibilityStatus, tuple[str, ...]]:
    reasons = [
        reason
        for record in _candidate_records(plan)
        if (reason := _source_reason(record, request)) is not None
    ]
    if reasons:
        return FeasibilityStatus.UNSUPPORTED, tuple(reasons)

    vessel = plan.vessel
    port = plan.port
    berth = port.berth
    required_vessel = (
        "dwt_tonnes",
        "usable_cargo_capacity_tonnes",
        "loa_m",
        "beam_m",
        "light_draft_m",
        "laden_draft_m",
        "speed_knots",
    )
    missing = [f"vessel.{name}" for name in required_vessel if getattr(vessel, name) is None]
    if port.requires_tide_window is None:
        missing.append("port.requires_tide_window")
    if berth is None:
        missing.append("port.berth")
    else:
        for name in ("max_loa_m", "max_beam_m", "allowed_commodities"):
            if getattr(berth, name) is None:
                missing.append(f"berth.{name}")
        if request.cargo.required_berth_type and berth.berth_type is None:
            missing.append("berth.berth_type")

    tide = plan.tide_window
    if port.requires_tide_window and tide is None:
        missing.append("port.tide_window")
    if tide is not None:
        if tide.port_id != port.port_id:
            reasons.append("Tide window belongs to a different port.")
        if tide.berth_id not in (None, berth.berth_id if berth else None):
            reasons.append("Tide window belongs to a different berth.")
        if (
            tide.starts_at.date() > request.evaluation_date
            or tide.ends_at.date() < request.evaluation_date
        ):
            reasons.append("Tide window is not active on evaluation_date.")

    # Missing tide data cannot make a known capacity or dimensional violation
    # undecidable. Check these independent limits before the missing-input exit.
    hard_failures = []
    try:
        wet_quantity = _weight_quantity(plan, WeightBasis.WMT)
    except ValueError as error:
        wet_quantity = None
        missing.append(str(error))
    capacity = vessel.usable_cargo_capacity_tonnes
    if wet_quantity is not None and capacity is not None and wet_quantity > capacity:
        hard_failures.append(f"Cargo {wet_quantity:g} WMT exceeds vessel capacity {capacity:g} WMT.")
    if berth is not None:
        for label, size, limit in (
            ("LOA", vessel.loa_m, berth.max_loa_m),
            ("beam", vessel.beam_m, berth.max_beam_m),
        ):
            if size is not None and limit is not None and size > limit:
                hard_failures.append(f"Vessel {label} {size:g} m exceeds berth limit {limit:g} m.")
    if port.max_dwt_tonnes is not None and vessel.dwt_tonnes is not None and vessel.dwt_tonnes > port.max_dwt_tonnes:
        hard_failures.append("Vessel DWT exceeds the port restriction.")
    if hard_failures:
        return FeasibilityStatus.INFEASIBLE, tuple(hard_failures)
    if missing:
        return FeasibilityStatus.INSUFFICIENT_DATA, tuple(
            reasons + [f"Missing mandatory input: {field}." for field in missing]
        )
    if reasons:
        return FeasibilityStatus.UNSUPPORTED, tuple(reasons)

    allowed_draft = port.max_draft_m
    if port.requires_tide_window and tide is not None:
        if tide.allowable_draft_m is None:
            return FeasibilityStatus.INSUFFICIENT_DATA, (
                "Tide window lacks allowable_draft_m.",
            )
        allowed_draft = (
            tide.allowable_draft_m
            if allowed_draft is None
            else min(allowed_draft, tide.allowable_draft_m)
        )
    if allowed_draft is None:
        return FeasibilityStatus.INSUFFICIENT_DATA, ("Port lacks an applicable draft limit.",)
    if allowed_draft < vessel.light_draft_m:
        reasons.append("Allowable draft is below vessel light draft.")
    elif allowed_draft <= vessel.laden_draft_m:
        permitted = vessel.usable_cargo_capacity_tonnes * (
            (allowed_draft - vessel.light_draft_m)
            / (vessel.laden_draft_m - vessel.light_draft_m)
        )
        if wet_quantity > permitted:
            reasons.append(
                f"Cargo {wet_quantity:g} WMT exceeds draft-limited intake {permitted:g} WMT."
            )
    if request.cargo.commodity not in berth.allowed_commodities:
        reasons.append("Commodity is not permitted at the berth.")
    if berth.allowed_vessel_classes is not None and vessel.vessel_class not in berth.allowed_vessel_classes:
        reasons.append("Vessel class is not compatible with the berth.")
    if (
        request.cargo.required_berth_type is not None
        and berth.berth_type != request.cargo.required_berth_type
    ):
        reasons.append("Berth type does not match the cargo requirement.")
    if reasons:
        return FeasibilityStatus.INFEASIBLE, tuple(reasons)
    return FeasibilityStatus.FEASIBLE, ()


def _oracle_cost(
    plan: CandidatePlan,
    request: DeterministicOptimizationInput,
) -> tuple[tuple[OracleCostLine, ...], float]:
    if plan.cost_input is None:
        raise ValueError("Candidate cost input is missing.")
    charges = plan.cost_input.charges
    codes = [charge.cost_code for charge in charges]
    required = {"freight", "port_charge", "handling", "waiting", "demurrage"}
    supported = required | {
        "port_dues",
        "bunker",
        "vessel_hire",
        "voyage",
        "other",
    }
    if len(codes) != len(set(codes)):
        raise ValueError("Duplicate cost code.")
    missing = sorted(required - set(codes))
    if missing:
        raise ValueError(f"Missing required charges: {', '.join(missing)}.")
    if set(codes) - supported:
        raise ValueError(f"Unsupported cost codes: {sorted(set(codes) - supported)}.")

    dry_tonnes = _weight_quantity(plan, WeightBasis.DMT)
    wet_tonnes: float | None = None
    wants_wet = any(
        charge.unit_basis.endswith("/WMT")
        or (
            charge.unit_basis.endswith("/tonne")
            and charge.quantity_basis is WeightBasis.WMT
        )
        for charge in charges
    )
    if plan.cargo.weight_basis is WeightBasis.WMT:
        wet_tonnes = plan.cargo.quantity_tonnes
    elif wants_wet:
        wet_tonnes = _weight_quantity(plan, WeightBasis.WMT)

    lines: list[OracleCostLine] = []
    for charge in charges:
        if charge.currency != request.currency:
            raise ValueError(
                f"Currency mismatch for {charge.cost_code}: {charge.currency}."
            )
        if charge.cost_code == "freight" and charge.unit_basis != f"{request.currency}/DMT":
            raise ValueError("Freight must be priced in currency/DMT.")
        denominator = charge.unit_basis.split("/", maxsplit=1)[1]
        if charge.cost_code == "port_charge" and denominator not in {"call", "voyage"}:
            raise ValueError("Port charge must be per call or voyage.")
        if charge.cost_code in {"waiting", "demurrage"} and denominator != "day":
            raise ValueError(f"{charge.cost_code} must be charged per day.")

        if denominator == "DMT":
            quantity = dry_tonnes
        elif denominator == "WMT":
            if wet_tonnes is None:
                raise ValueError("Moisture data is needed for a WMT charge.")
            quantity = wet_tonnes
        elif denominator == "tonne":
            if charge.quantity_basis is WeightBasis.DMT:
                quantity = dry_tonnes
            elif charge.quantity_basis is WeightBasis.WMT and wet_tonnes is not None:
                quantity = wet_tonnes
            else:
                raise ValueError(f"{charge.cost_code} lacks a resolvable quantity basis.")
        elif denominator == "day":
            if charge.cost_code == "waiting":
                quantity = plan.cost_input.waiting_days
            elif charge.cost_code == "demurrage":
                quantity = plan.cost_input.demurrage_days
            elif charge.cost_code in plan.cost_input.additional_quantities:
                quantity = plan.cost_input.additional_quantities[charge.cost_code]
            else:
                raise ValueError(f"{charge.cost_code} billable days are missing.")
        elif denominator in {"call", "voyage"}:
            quantity = 1.0
        else:
            raise ValueError(f"Unsupported unit {charge.unit_basis}.")

        if charge.cost_code == "other" and charge.included_in_freight is None:
            raise ValueError("Other charges must explicitly state freight inclusion.")
        amount = (
            0.0
            if charge.included_in_freight is True
            else charge.amount * quantity
        )
        if not math.isfinite(amount):
            raise ValueError(f"Non-finite amount for {charge.cost_code}.")
        lines.append(
            OracleCostLine(
                cost_code=charge.cost_code,
                quantity=quantity,
                rate=charge.amount,
                rate_unit=charge.unit_basis,
                amount=amount,
            )
        )
    return tuple(lines), sum(line.amount for line in lines)


def enumerate_direct_plans(
    request: DeterministicOptimizationInput,
    *,
    relative_tolerance: float = 1e-9,
    absolute_tolerance: float = 1e-7,
) -> BruteForceResult:
    """Exhaustively check each supplied candidate without calling MILP helpers."""
    identifiers = [_candidate_key(plan) for plan in request.candidate_plans]
    if len(set(identifiers)) != len(identifiers):
        evaluations = tuple(
            OracleCandidateEvaluation(
                candidate_id=_candidate_key(plan),
                feasibility=FeasibilityStatus.UNSUPPORTED,
                objective_amount=None,
                cost_lines=(),
                reasons=("Duplicate candidate identifier.",),
            )
            for plan in request.candidate_plans
        )
        return BruteForceResult(
            SolverStatus.INVALID_INPUT, None, (), (), evaluations
        )

    evaluations: list[OracleCandidateEvaluation] = []
    feasible: list[tuple[str, float]] = []
    for plan in request.candidate_plans:
        candidate_id = _candidate_key(plan)
        physical_status, reasons = _check_physical(plan, request)
        if physical_status is not FeasibilityStatus.FEASIBLE:
            evaluations.append(
                OracleCandidateEvaluation(
                    candidate_id, physical_status, None, (), reasons
                )
            )
            continue
        try:
            cost_lines, total = _oracle_cost(plan, request)
        except ValueError as error:
            evaluations.append(
                OracleCandidateEvaluation(
                    candidate_id,
                    FeasibilityStatus.INSUFFICIENT_DATA,
                    None,
                    (),
                    (str(error),),
                )
            )
            continue
        evaluations.append(
            OracleCandidateEvaluation(
                candidate_id, FeasibilityStatus.FEASIBLE, total, cost_lines, ()
            )
        )
        feasible.append((candidate_id, total))

    if not request.candidate_plans:
        status = SolverStatus.INVALID_INPUT
        best_cost = None
        optimal_ids: tuple[str, ...] = ()
    elif not feasible:
        states = {item.feasibility for item in evaluations}
        if FeasibilityStatus.UNSUPPORTED in states:
            status = SolverStatus.UNSUPPORTED
        elif FeasibilityStatus.INSUFFICIENT_DATA in states:
            status = SolverStatus.INSUFFICIENT_DATA
        elif states == {FeasibilityStatus.INFEASIBLE}:
            status = SolverStatus.INFEASIBLE
        else:
            status = SolverStatus.INSUFFICIENT_DATA
        best_cost = None
        optimal_ids = ()
    else:
        status = SolverStatus.OPTIMAL
        best_cost = min(cost for _, cost in feasible)
        optimal_ids = tuple(
            sorted(
                candidate_id
                for candidate_id, cost in feasible
                if math.isclose(
                    cost,
                    best_cost,
                    rel_tol=relative_tolerance,
                    abs_tol=absolute_tolerance,
                )
            )
        )
    return BruteForceResult(
        status=status,
        objective_value=best_cost,
        feasible_candidate_ids=tuple(sorted(candidate_id for candidate_id, _ in feasible)),
        optimal_candidate_ids=optimal_ids,
        candidate_evaluations=tuple(evaluations),
    )


def verify_milp_result(
    request: DeterministicOptimizationInput,
    result: OptimizationResult,
    *,
    relative_tolerance: float = 1e-9,
    absolute_tolerance: float = 1e-7,
) -> OracleComparison:
    """Compare SCIP's candidate set and optimum with independent enumeration."""
    oracle = enumerate_direct_plans(
        request,
        relative_tolerance=relative_tolerance,
        absolute_tolerance=absolute_tolerance,
    )
    mismatches: list[str] = []
    if tuple(sorted(result.feasible_candidate_ids)) != oracle.feasible_candidate_ids:
        mismatches.append("MILP and oracle feasible candidate sets differ.")
    if oracle.objective_value is None:
        if result.objective_value is not None or result.selected_plan is not None:
            mismatches.append("MILP selected a plan although the oracle found no feasible plan.")
        if result.status is not oracle.status:
            mismatches.append(
                f"MILP status {result.status.value} differs from oracle {oracle.status.value}."
            )
    else:
        if result.status is not SolverStatus.OPTIMAL:
            mismatches.append("MILP did not certify an optimal solution.")
        if result.objective_value is None or not math.isclose(
            result.objective_value,
            oracle.objective_value,
            rel_tol=relative_tolerance,
            abs_tol=absolute_tolerance,
        ):
            mismatches.append("MILP objective differs from the brute-force optimum.")
        if (
            result.selected_plan is None
            or result.selected_plan.candidate_id not in oracle.optimal_candidate_ids
        ):
            mismatches.append("MILP selection is not an oracle-optimal candidate.")
    return OracleComparison(not mismatches, tuple(mismatches), oracle)


@dataclass(frozen=True)
class TransportationOracleEvaluation:
    candidate_id: str
    feasibility: FeasibilityStatus
    objective_amount: float | None
    cost_lines: tuple[OracleCostLine, ...]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class TransportationOracleResult:
    status: SolverStatus
    objective_value: float | None
    feasible_candidate_ids: tuple[str, ...]
    optimal_candidate_ids: tuple[str, ...]
    candidate_evaluations: tuple[TransportationOracleEvaluation, ...]


@dataclass(frozen=True)
class TransportationOracleComparison:
    verified: bool
    mismatches: tuple[str, ...]
    oracle_result: TransportationOracleResult


def _transport_source_reason(
    provenance: Provenance,
    verification_status: str,
    source_tag: str,
    mode: ValidationMode,
    evaluation_date: date,
) -> str | None:
    verified = (
        provenance.data_status is DataStatus.VERIFIED
        and verification_status == "verified"
        and source_tag == "verified"
    )
    synthetic = (
        provenance.data_status is DataStatus.ASSUMED
        and verification_status.startswith("synthetic_")
        and source_tag == "synthetic"
    )
    if mode is ValidationMode.OPERATIONAL:
        if not verified:
            return "Operational evaluation requires verified source records."
        if provenance.effective_from is None or provenance.effective_to is None:
            return "Operational source record lacks bounded effective dates."
    elif not (verified or synthetic):
        return "Development evaluation rejects unsupported source classification."
    if (
        provenance.effective_from is not None
        and evaluation_date < provenance.effective_from
    ) or (
        provenance.effective_to is not None
        and evaluation_date > provenance.effective_to
    ):
        return "Source record is not effective on the evaluation date."
    return None


def _oracle_tide_draft(
    slot: TideSlotCandidate,
) -> tuple[float | None, FeasibilityStatus | None, str | None]:
    if slot.draft_limit_kind is None or slot.under_keel_clearance_included is None:
        return None, FeasibilityStatus.INSUFFICIENT_DATA, "Tide draft/UKC semantics are missing."
    if slot.draft_limit_kind is DraftLimitKind.TIDE_HEIGHT:
        return None, FeasibilityStatus.UNSUPPORTED, "Tide height has no sourced draft conversion."
    if (
        slot.draft_limit_kind is DraftLimitKind.ALLOWABLE_DRAFT
        and not slot.under_keel_clearance_included
    ):
        return None, FeasibilityStatus.INSUFFICIENT_DATA, "Allowable draft excludes unquantified UKC."
    if slot.draft_limit_kind is DraftLimitKind.ALLOWABLE_DRAFT:
        if slot.window.allowable_draft_m is None:
            return None, FeasibilityStatus.INSUFFICIENT_DATA, "Tide window has no allowable draft."
        return slot.window.allowable_draft_m, None, None
    if slot.source_depth_m is None or slot.required_ukc_m is None:
        return None, FeasibilityStatus.INSUFFICIENT_DATA, "Channel depth/UKC data is incomplete."
    effective = slot.source_depth_m - slot.required_ukc_m
    if effective <= 0:
        return None, FeasibilityStatus.INFEASIBLE, "UKC leaves no positive allowable draft."
    return effective, None, None


def _oracle_wait_decision(
    decision,
    mode: ValidationMode,
    evaluation_date: date,
    currency: str,
) -> tuple[FeasibilityStatus, tuple[str, ...], tuple[OracleCostLine, ...]]:
    reasons: list[str] = []
    if decision.feasibility_status is not FeasibilityStatus.FEASIBLE:
        return (
            decision.feasibility_status,
            decision.rejection_reasons or ("Tide/wait decision is not feasible.",),
            (),
        )
    slot = decision.tide_slot
    window = slot.window
    source_error = _transport_source_reason(
        window.provenance,
        window.verification_status,
        window.source_tag,
        mode,
        evaluation_date,
    )
    if source_error:
        return FeasibilityStatus.UNSUPPORTED, (source_error,), ()
    arrival = decision.estimated_arrival_at
    if not (
        decision.arrival_window.earliest_arrival_at
        <= arrival
        <= decision.arrival_window.latest_arrival_at
    ):
        return FeasibilityStatus.INFEASIBLE, ("Arrival is outside its declared arrival window.",), ()
    if window.port_id != decision.port_id or (
        window.berth_id is not None and decision.berth_id != window.berth_id
    ):
        return FeasibilityStatus.UNSUPPORTED, ("Tide window is for a different port or berth.",), ()
    if (
        arrival > window.ends_at
        or slot.transit_duration_hours is None
        or slot.handling_duration_hours is None
    ):
        if arrival > window.ends_at:
            return FeasibilityStatus.INFEASIBLE, ("Arrival is after the tide window closes.",), ()
        return FeasibilityStatus.INSUFFICIENT_DATA, ("Tide transit or handling duration is missing.",), ()
    entry = max(arrival, window.starts_at)
    transit_end = entry + timedelta(hours=slot.transit_duration_hours)
    delivery = transit_end + timedelta(hours=slot.handling_duration_hours)
    waiting_hours = max(0.0, (entry - arrival).total_seconds() / 3600)
    if transit_end > window.ends_at:
        return FeasibilityStatus.INFEASIBLE, ("Transit does not fit within the tide window.",), ()
    if delivery > decision.delivery_deadline:
        return FeasibilityStatus.INFEASIBLE, ("Tide waiting/transit/handling misses the deadline.",), ()
    for field_name, expected in (
        ("entry_at", entry),
        ("transit_complete_at", transit_end),
        ("delivery_at", delivery),
    ):
        actual = getattr(decision, field_name)
        if actual is None or abs((actual - expected).total_seconds()) > 1e-6:
            reasons.append(f"Stored {field_name} does not match independent schedule calculation.")
    if decision.waiting_hours is None or not math.isclose(
        decision.waiting_hours, waiting_hours, rel_tol=1e-10, abs_tol=1e-7
    ):
        reasons.append("Stored waiting_hours does not match independent schedule calculation.")
    if reasons:
        return FeasibilityStatus.UNSUPPORTED, tuple(reasons), ()
    if (
        decision.laytime_hours is None
        or decision.counted_hours_before_waiting is None
        or decision.waiting_counts_toward_laytime is None
    ):
        return FeasibilityStatus.INSUFFICIENT_DATA, ("Contractual laytime/counting policy is missing.",), ()
    counted = decision.counted_hours_before_waiting
    if decision.waiting_counts_toward_laytime:
        counted += waiting_hours
    demurrage_days = max(0.0, counted - decision.laytime_hours) / 24
    lines: list[OracleCostLine] = []
    waiting_days = waiting_hours / 24
    for code, days, rate in (
        ("waiting", waiting_days, decision.waiting_rate),
        ("demurrage", demurrage_days, decision.demurrage_rate),
    ):
        if days <= 0:
            continue
        if rate is None:
            return (
                FeasibilityStatus.INSUFFICIENT_DATA,
                (f"Positive {code} time has no explicit rate.",),
                (),
            )
        if rate.cost_code != code or rate.unit_basis != f"{currency}/day" or rate.currency != currency:
            return (
                FeasibilityStatus.UNSUPPORTED,
                (f"{code} rate must explicitly use {currency}/day.",),
                (),
            )
        rate_source_error = _transport_source_reason(
            rate.provenance,
            rate.verification_status,
            rate.source_tag,
            mode,
            evaluation_date,
        )
        if rate_source_error:
            return FeasibilityStatus.UNSUPPORTED, (rate_source_error,), ()
        amount = rate.amount * days
        lines.append(
            OracleCostLine(
                cost_code=code,
                quantity=days,
                rate=rate.amount,
                rate_unit=rate.unit_basis,
                amount=amount,
                scope_id=(
                    f"tide_wait:{decision.vessel_id}:"
                    f"{decision.port_id}:{decision.tide_slot.slot_id}"
                ),
            )
        )
    if decision.cost_error:
        return FeasibilityStatus.INSUFFICIENT_DATA, (decision.cost_error,), ()
    if decision.cost_breakdown is None:
        return FeasibilityStatus.INSUFFICIENT_DATA, ("Tide decision cost breakdown is missing.",), ()
    stored = {(line.cost_code, line.scope_id): line for line in decision.cost_breakdown.lines}
    expected = {(line.cost_code, line.scope_id): line for line in lines}
    if set(stored) != set(expected):
        return FeasibilityStatus.UNSUPPORTED, ("Tide cost lines differ from independent calculation.", ())
    for key, line in expected.items():
        actual = stored[key]
        if (
            not math.isclose(actual.amount, line.amount, rel_tol=1e-10, abs_tol=1e-7)
            or not math.isclose(actual.quantity, line.quantity, rel_tol=1e-10, abs_tol=1e-7)
            or actual.rate_unit != line.rate_unit
            or actual.currency != currency
        ):
            return FeasibilityStatus.UNSUPPORTED, ("Tide cost line amount/basis mismatch.", ())
    if not math.isclose(
        decision.cost_breakdown.total_amount,
        sum(line.amount for line in lines),
        rel_tol=1e-10,
        abs_tol=1e-7,
    ):
        return FeasibilityStatus.UNSUPPORTED, ("Tide cost total mismatch.", ())
    return FeasibilityStatus.FEASIBLE, (), tuple(lines)


def _oracle_leg_physical(
    cargo: CargoRequest,
    leg,
    port: PortConstraint,
    slot: TideSlotCandidate | None,
    evaluation_date: date,
    mode: ValidationMode,
) -> tuple[FeasibilityStatus, tuple[str, ...]]:
    reasons: list[str] = []
    records = [(leg.vessel.provenance, leg.vessel.verification_status, leg.vessel.source_tag),
               (port.provenance, port.verification_status, port.source_tag)]
    if port.berth is not None:
        records.append((port.berth.provenance, port.berth.verification_status, port.berth.source_tag))
    for provenance, verification, source_tag in records:
        reason = _transport_source_reason(
            provenance, verification, source_tag, mode, evaluation_date
        )
        if reason:
            return FeasibilityStatus.UNSUPPORTED, (reason,)
    vessel = leg.vessel
    berth = port.berth
    required_vessel = (
        "dwt_tonnes", "usable_cargo_capacity_tonnes", "loa_m", "beam_m",
        "light_draft_m", "laden_draft_m", "speed_knots",
    )
    missing = [name for name in required_vessel if getattr(vessel, name) is None]
    if port.requires_tide_window is None:
        missing.append("port.requires_tide_window")
    if berth is None:
        missing.append("berth")
    else:
        missing.extend(
            f"berth.{name}"
            for name in ("max_loa_m", "max_beam_m", "allowed_commodities")
            if getattr(berth, name) is None
        )
    if missing:
        return FeasibilityStatus.INSUFFICIENT_DATA, tuple(
            f"Missing mandatory input: {field}." for field in missing
        )
    quantity = leg.cargo_quantity_tonnes
    basis = leg.weight_basis
    if basis is WeightBasis.WMT:
        wet = quantity
    elif cargo.moisture_percent is None or not 0 <= cargo.moisture_percent < 100:
        return FeasibilityStatus.INSUFFICIENT_DATA, ("Moisture is required for vessel WMT checks.",)
    else:
        wet = quantity / (1 - cargo.moisture_percent / 100)
    if wet > vessel.usable_cargo_capacity_tonnes:
        return FeasibilityStatus.UNSUPPORTED, ("Leg exceeds vessel capacity; multiple voyages are not modelled.",)
    allowed = port.max_draft_m
    if port.requires_tide_window:
        if slot is None:
            return FeasibilityStatus.INSUFFICIENT_DATA, ("Required tide slot is missing.",)
        if slot.window.port_id != port.port_id or (
            slot.window.berth_id not in (None, berth.berth_id)
        ):
            return FeasibilityStatus.UNSUPPORTED, ("Tide slot belongs to a different port/berth.",)
        tide_reason = _transport_source_reason(
            slot.window.provenance,
            slot.window.verification_status,
            slot.window.source_tag,
            mode,
            evaluation_date,
        )
        if tide_reason:
            return FeasibilityStatus.UNSUPPORTED, (tide_reason,)
        tide_draft, tide_status, tide_error = _oracle_tide_draft(slot)
        if tide_status is not None:
            return tide_status, (tide_error or "Tide draft limit is unsupported.",)
        allowed = tide_draft if allowed is None else min(allowed, tide_draft)
    if allowed is None:
        return FeasibilityStatus.INSUFFICIENT_DATA, ("No effective draft limit is supplied.",)
    if allowed < vessel.light_draft_m:
        reasons.append("Allowable draft is below vessel light draft.")
    elif vessel.laden_draft_m <= vessel.light_draft_m:
        return FeasibilityStatus.INSUFFICIENT_DATA, ("Vessel laden draft must exceed light draft.",)
    else:
        fraction = min(
            1.0,
            max(0.0, (allowed - vessel.light_draft_m) / (vessel.laden_draft_m - vessel.light_draft_m)),
        )
        permitted = vessel.usable_cargo_capacity_tonnes * fraction
        if wet > permitted and not math.isclose(wet, permitted, rel_tol=0.0, abs_tol=1e-8):
            reasons.append(f"Cargo {wet:g} WMT exceeds independent draft intake {permitted:g} WMT.")
    if vessel.loa_m > berth.max_loa_m:
        reasons.append("Vessel LOA exceeds berth limit.")
    if vessel.beam_m > berth.max_beam_m:
        reasons.append("Vessel beam exceeds berth limit.")
    if port.max_dwt_tonnes is not None and vessel.dwt_tonnes > port.max_dwt_tonnes:
        reasons.append("Vessel DWT exceeds port limit.")
    if berth.allowed_commodities is not None and cargo.commodity not in berth.allowed_commodities:
        reasons.append("Commodity is not allowed at berth.")
    if berth.allowed_vessel_classes is not None and vessel.vessel_class not in berth.allowed_vessel_classes:
        reasons.append("Vessel class is not allowed at berth.")
    if cargo.required_berth_type is not None and berth.berth_type != cargo.required_berth_type:
        reasons.append("Required berth type does not match.")
    return (
        FeasibilityStatus.INFEASIBLE if reasons else FeasibilityStatus.FEASIBLE,
        tuple(reasons),
    )


def _oracle_quantity(
    quantity: float,
    source_basis: WeightBasis,
    target_basis: WeightBasis,
    moisture_percent: float | None,
) -> float:
    if source_basis is target_basis:
        return quantity
    if moisture_percent is None or not 0 <= moisture_percent < 100:
        raise ValueError("A valid moisture percentage is required for WMT/DMT conversion.")
    dry_fraction = 1 - moisture_percent / 100
    return quantity * dry_fraction if target_basis is WeightBasis.DMT else quantity / dry_fraction


def _oracle_rate_line(
    charge: CostParameters,
    quantity_tonnes: float,
    basis: WeightBasis,
    moisture_percent: float | None,
    currency: str,
    scope_id: str,
    explicit_quantities: dict[str, float] | None = None,
) -> OracleCostLine:
    if charge.currency != currency:
        raise ValueError(f"{scope_id}:{charge.cost_code} uses the wrong currency.")
    denominator = charge.unit_basis.split("/", maxsplit=1)[1]
    if denominator in {"DMT", "WMT"}:
        quantity = _oracle_quantity(
            quantity_tonnes, basis, WeightBasis(denominator), moisture_percent
        )
    elif denominator == "tonne":
        if charge.quantity_basis is None:
            raise ValueError(f"{scope_id}:{charge.cost_code} lacks a quantity basis.")
        quantity = _oracle_quantity(
            quantity_tonnes, basis, charge.quantity_basis, moisture_percent
        )
    elif denominator in {"day", "call", "voyage"}:
        if explicit_quantities is None or charge.cost_code not in explicit_quantities:
            raise ValueError(f"{scope_id}:{charge.cost_code} quantity is missing.")
        quantity = explicit_quantities[charge.cost_code]
        if not math.isfinite(quantity) or quantity < 0:
            raise ValueError(f"{scope_id}:{charge.cost_code} quantity is invalid.")
    else:
        raise ValueError(f"{scope_id}:{charge.cost_code} unit is unsupported.")
    if charge.cost_code == "other" and charge.included_in_freight is None:
        raise ValueError(f"{scope_id}:other must explicitly state freight inclusion.")
    amount = 0.0 if charge.included_in_freight is True else charge.amount * quantity
    return OracleCostLine(
        cost_code=charge.cost_code,
        quantity=quantity,
        rate=charge.amount,
        rate_unit=charge.unit_basis,
        amount=amount,
        scope_id=scope_id,
    )


def _oracle_complete_plan(
    plan: MultiLegTransportationPlan,
    request: TransportationOptimizationInput,
) -> tuple[FeasibilityStatus, float | None, tuple[OracleCostLine, ...], tuple[str, ...]]:
    reasons: list[str] = []
    if plan.cargo != request.cargo:
        return FeasibilityStatus.UNSUPPORTED, None, (), ("Candidate cargo differs from the request.",)
    source_records = []
    for leg in plan.legs:
        for record in (leg.vessel, leg.origin, leg.destination):
            source_records.append(
                (record.provenance, record.verification_status, record.source_tag)
            )
        for port in (leg.origin, leg.destination):
            if port.berth is not None:
                source_records.append(
                    (port.berth.provenance, port.berth.verification_status, port.berth.source_tag)
                )
        source_records.extend(
            (charge.provenance, charge.verification_status, charge.source_tag)
            for charge in leg.cost_parameters
        )
        for slot in (leg.origin_tide_slot, leg.destination_tide_slot):
            if slot is not None:
                source_records.append(
                    (
                        slot.window.provenance,
                        slot.window.verification_status,
                        slot.window.source_tag,
                    )
                )
    if plan.transfer_service is not None:
        service = plan.transfer_service
        source_records.append(
            (service.provenance, service.verification_status, service.source_tag)
        )
        source_records.extend(
            (charge.provenance, charge.verification_status, charge.source_tag)
            for charge in service.cost_parameters
        )
    for provenance, verification, source_tag in source_records:
        source_error = _transport_source_reason(
            provenance,
            verification,
            source_tag,
            request.validation_mode,
            request.evaluation_date,
        )
        if source_error:
            return FeasibilityStatus.UNSUPPORTED, None, (), (source_error,)
    allocation = plan.allocation
    if (
        allocation.weight_basis is not request.cargo.weight_basis
        or not math.isclose(
            allocation.requested_quantity_tonnes,
            request.cargo.quantity_tonnes,
            rel_tol=1e-10,
            abs_tol=1e-7,
        )
    ):
        return FeasibilityStatus.UNSUPPORTED, None, (), ("Cargo allocation basis/quantity differs.",)
    if not math.isclose(
        allocation.requested_quantity_tonnes,
        allocation.retained_quantity_tonnes + allocation.transferred_quantity_tonnes,
        rel_tol=1e-10,
        abs_tol=1e-7,
    ) or not math.isclose(
        allocation.requested_quantity_tonnes,
        allocation.delivered_quantity_tonnes + allocation.loss_quantity_tonnes,
        rel_tol=1e-10,
        abs_tol=1e-7,
    ):
        return FeasibilityStatus.INFEASIBLE, None, (), ("Cargo allocation does not conserve mass.",)
    if allocation.loss_quantity_tonnes > 1e-7 or not math.isclose(
        allocation.delivered_quantity_tonnes,
        allocation.requested_quantity_tonnes,
        rel_tol=1e-10,
        abs_tol=1e-7,
    ):
        return FeasibilityStatus.INFEASIBLE, None, (), ("Requested cargo is not fully delivered.",)

    waiting_costs: list[OracleCostLine] = []
    for decision in plan.waiting_decisions:
        status, wait_reasons, lines = _oracle_wait_decision(
            decision,
            request.validation_mode,
            request.evaluation_date,
            request.currency,
        )
        if status is not FeasibilityStatus.FEASIBLE:
            return status, None, (), wait_reasons
        waiting_costs.extend(lines)

    for leg in plan.legs:
        for port, slot, endpoint_date in (
            (leg.origin, leg.origin_tide_slot, leg.departure_at.date()),
            (leg.destination, leg.destination_tide_slot, leg.arrival_at.date()),
        ):
            matched_decision = next(
                (
                    decision
                    for decision in plan.waiting_decisions
                    if slot is not None
                    and decision.vessel_id == leg.vessel.vessel_id
                    and decision.port_id == port.port_id
                    and decision.tide_slot.slot_id == slot.slot_id
                ),
                None,
            )
            if port.requires_tide_window and matched_decision is None:
                return FeasibilityStatus.INSUFFICIENT_DATA, None, (), (
                    f"Missing evaluated tide decision for {leg.leg_id} at {port.port_id}.",
                )
            if (
                port.requires_tide_window
                and matched_decision is not None
                and matched_decision.estimated_arrival_at != leg.arrival_at
            ):
                return FeasibilityStatus.UNSUPPORTED, None, (), (
                    f"Tide ETA does not match the explicit arrival time on leg {leg.leg_id}.",
                )
            status, leg_reasons = _oracle_leg_physical(
                request.cargo, leg, port, slot, endpoint_date, request.validation_mode
            )
            if status is not FeasibilityStatus.FEASIBLE:
                return status, None, (), leg_reasons

    transfer_lines: list[OracleCostLine] = []
    if plan.mode is HandlingMode.DIRECT:
        if len(plan.legs) != 1 or plan.transfer_service is not None:
            return FeasibilityStatus.UNSUPPORTED, None, (), ("Direct plan must contain exactly one leg and no transfer service.",)
    elif plan.transfer_service is None:
        return FeasibilityStatus.INSUFFICIENT_DATA, None, (), ("Transfer service is missing.",)
    else:
        service = plan.transfer_service
        source_error = _transport_source_reason(
            service.provenance,
            service.verification_status,
            service.source_tag,
            request.validation_mode,
            request.evaluation_date,
        )
        if source_error:
            return FeasibilityStatus.UNSUPPORTED, None, (), (source_error,)
        if service.mode is not plan.mode:
            return FeasibilityStatus.UNSUPPORTED, None, (), ("Transfer mode does not match service.",)
        if service.available is not True:
            return (
                FeasibilityStatus.INFEASIBLE if service.available is False else FeasibilityStatus.INSUFFICIENT_DATA,
                None,
                (),
                ("Transfer service is unavailable or availability is missing.",),
            )
        if (
            service.capacity_tonnes is None
            or service.throughput_tonnes_per_day is None
            or service.loss_percent is None
            or service.delay_hours is None
            or service.allowed_commodities is None
        ):
            return FeasibilityStatus.INSUFFICIENT_DATA, None, (), ("Transfer service data is incomplete.",)
        if request.cargo.commodity not in service.allowed_commodities:
            return FeasibilityStatus.INFEASIBLE, None, (), ("Transfer service forbids the commodity.",)
        if plan.mode is HandlingMode.LIGHTERAGE:
            decision = plan.lighterage_decision
            if decision is None or len(plan.legs) != 2:
                return FeasibilityStatus.INSUFFICIENT_DATA, None, (), ("Complete mother and onward lighterage legs are required.",)
            try:
                loaded_wmt = _oracle_quantity(
                    request.cargo.quantity_tonnes,
                    request.cargo.weight_basis,
                    WeightBasis.WMT,
                    request.cargo.moisture_percent,
                )
            except ValueError as error:
                return FeasibilityStatus.INSUFFICIENT_DATA, None, (), (str(error),)
            mother = next(
                (leg for leg in plan.legs if leg.vessel.vessel_id == decision.mother_vessel_id),
                None,
            )
            onward = next(
                (leg for leg in plan.legs if leg.leg_id == decision.onward_leg_id),
                None,
            )
            if mother is None or onward is None or mother is onward:
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Mother or lightered onward leg is not identified.",)
            if (
                mother.origin.port_id != service.origin_port_id
                or mother.destination.port_id != service.destination_port_id
                or onward.origin.port_id != service.origin_port_id
                or onward.destination.port_id != service.destination_port_id
            ):
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Lighterage legs do not deliver retained and lightered cargo to the requested destination.",)
            if decision.feasibility_status is not FeasibilityStatus.FEASIBLE:
                return decision.feasibility_status, None, (), decision.rejection_reasons
            vessel = mother.vessel
            if (
                vessel.usable_cargo_capacity_tonnes is None
                or vessel.light_draft_m is None
                or vessel.laden_draft_m is None
                or vessel.laden_draft_m <= vessel.light_draft_m
            ):
                return FeasibilityStatus.INSUFFICIENT_DATA, None, (), ("Mother-vessel draft intake data is incomplete.",)
            allowed = decision.allowable_draft_m
            if allowed < vessel.light_draft_m:
                return FeasibilityStatus.INFEASIBLE, None, (), ("Allowable draft is below mother-vessel light draft.",)
            intake = vessel.usable_cargo_capacity_tonnes * (
                (allowed - vessel.light_draft_m) / (vessel.laden_draft_m - vessel.light_draft_m)
            )
            intake = min(vessel.usable_cargo_capacity_tonnes, max(0.0, intake))
            retained = min(loaded_wmt, intake)
            lightered = loaded_wmt - retained
            loss = lightered * service.loss_percent / 100
            expected_draft = vessel.light_draft_m + retained / vessel.usable_cargo_capacity_tonnes * (
                vessel.laden_draft_m - vessel.light_draft_m
            )
            sourced_limits: list[float] = []
            for port, slot in (
                (mother.origin, mother.origin_tide_slot),
                (mother.destination, mother.destination_tide_slot),
            ):
                if port.max_draft_m is not None:
                    sourced_limits.append(port.max_draft_m)
                if port.requires_tide_window is True:
                    if slot is None:
                        return FeasibilityStatus.INSUFFICIENT_DATA, None, (), (
                            f"Missing source draft slot for lighterage port {port.port_id}.",
                        )
                    tide_limit, tide_status, tide_reason = _oracle_tide_draft(slot)
                    if tide_status is not None or tide_limit is None:
                        return tide_status or FeasibilityStatus.INSUFFICIENT_DATA, None, (), (
                            tide_reason or "Tide draft source is unavailable.",
                        )
                    sourced_limits.append(tide_limit)
            if not sourced_limits or not math.isclose(
                min(sourced_limits), allowed, rel_tol=1e-9, abs_tol=1e-6
            ):
                return FeasibilityStatus.UNSUPPORTED, None, (), (
                    "Lighterage allowable draft is not the most restrictive source-backed leg limit.",
                )
            for actual, expected, label in (
                (decision.loaded_quantity_wmt, loaded_wmt, "loaded quantity"),
                (decision.retained_quantity_wmt, retained, "retained quantity"),
                (decision.lightered_quantity_wmt, lightered, "lightered quantity"),
                (decision.loss_quantity_wmt, loss, "transfer loss"),
                (decision.delivered_quantity_wmt, loaded_wmt - loss, "delivered quantity"),
                (decision.post_lighterage_draft_m, expected_draft, "post-lighterage draft"),
            ):
                if actual is None or not math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-6):
                    return FeasibilityStatus.UNSUPPORTED, None, (), (
                        f"Stored lighterage {label} differs from independent calculation.",
                    )
            if lightered <= 1e-7:
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Lighterage is unnecessary for this cargo.",)
            if lightered > service.capacity_tonnes:
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Lighterage exceeds single-operation service capacity.",)
            if not math.isclose(
                _oracle_quantity(mother.cargo_quantity_tonnes, mother.weight_basis, WeightBasis.WMT, request.cargo.moisture_percent),
                retained,
                rel_tol=1e-9,
                abs_tol=1e-6,
            ) or not math.isclose(
                _oracle_quantity(onward.cargo_quantity_tonnes, onward.weight_basis, WeightBasis.WMT, request.cargo.moisture_percent),
                lightered - loss,
                rel_tol=1e-9,
                abs_tol=1e-6,
            ):
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Leg cargo quantities do not conserve lightered cargo.",)
            if loss > 1e-7:
                return FeasibilityStatus.INFEASIBLE, None, (), ("Lighterage loss prevents full delivery.",)
            allocation_retained = _oracle_quantity(
                retained, WeightBasis.WMT, request.cargo.weight_basis,
                request.cargo.moisture_percent,
            )
            allocation_transferred = _oracle_quantity(
                lightered, WeightBasis.WMT, request.cargo.weight_basis,
                request.cargo.moisture_percent,
            )
            allocation_loss = _oracle_quantity(
                loss, WeightBasis.WMT, request.cargo.weight_basis,
                request.cargo.moisture_percent,
            )
            if (
                not math.isclose(allocation.retained_quantity_tonnes, allocation_retained, rel_tol=1e-9, abs_tol=1e-6)
                or not math.isclose(allocation.transferred_quantity_tonnes, allocation_transferred, rel_tol=1e-9, abs_tol=1e-6)
                or not math.isclose(allocation.loss_quantity_tonnes, allocation_loss, rel_tol=1e-9, abs_tol=1e-6)
            ):
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Cargo allocation does not match independent lighterage split.",)
            service_quantity = lightered
            duration = service.delay_hours + lightered / service.throughput_tonnes_per_day * 24
            expected_decision_duration = decision.transfer_duration_hours
            if not math.isclose(expected_decision_duration, duration, rel_tol=1e-9, abs_tol=1e-6):
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Lighterage duration differs from independent calculation.",)
        else:
            decision = plan.transshipment_decision
            if decision is None or len(plan.legs) != 2:
                return FeasibilityStatus.INSUFFICIENT_DATA, None, (), ("Transshipment requires two explicit legs.",)
            if decision.feasibility_status is not FeasibilityStatus.FEASIBLE:
                return decision.feasibility_status, None, (), decision.rejection_reasons
            first, second = plan.legs
            try:
                quantity_wmt = _oracle_quantity(
                    request.cargo.quantity_tonnes,
                    request.cargo.weight_basis,
                    WeightBasis.WMT,
                    request.cargo.moisture_percent,
                )
            except ValueError as error:
                return FeasibilityStatus.INSUFFICIENT_DATA, None, (), (str(error),)
            if (
                first.origin.port_id != service.origin_port_id
                or first.destination.port_id != decision.intermediate_port_id
                or second.origin.port_id != decision.intermediate_port_id
                or second.destination.port_id != service.destination_port_id
                or service.intermediate_port_id != decision.intermediate_port_id
            ):
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Transshipment route is not origin-hub-destination.",)
            loss_wmt = quantity_wmt * service.loss_percent / 100
            delivered_wmt = quantity_wmt - loss_wmt
            if (
                not math.isclose(decision.cargo_quantity_tonnes, request.cargo.quantity_tonnes, rel_tol=1e-9, abs_tol=1e-6)
                or not math.isclose(decision.loss_quantity_tonnes, request.cargo.quantity_tonnes * service.loss_percent / 100, rel_tol=1e-9, abs_tol=1e-6)
                or not math.isclose(decision.delivered_quantity_tonnes, request.cargo.quantity_tonnes - decision.loss_quantity_tonnes, rel_tol=1e-9, abs_tol=1e-6)
            ):
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Transshipment decision cargo/loss values are inconsistent.",)
            if loss_wmt > 1e-7:
                return FeasibilityStatus.INFEASIBLE, None, (), ("Transshipment loss prevents full delivery.",)
            if (
                allocation.retained_quantity_tonnes > 1e-7
                or not math.isclose(
                    allocation.transferred_quantity_tonnes,
                    request.cargo.quantity_tonnes,
                    rel_tol=1e-9,
                    abs_tol=1e-6,
                )
            ):
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Transshipment allocation must transfer the complete requested cargo.",)
            if quantity_wmt > service.capacity_tonnes:
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Transshipment exceeds single-operation service capacity.",)
            for leg in (first, second):
                leg_wmt = _oracle_quantity(leg.cargo_quantity_tonnes, leg.weight_basis, WeightBasis.WMT, request.cargo.moisture_percent)
                if not math.isclose(leg_wmt, quantity_wmt, rel_tol=1e-9, abs_tol=1e-6):
                    return FeasibilityStatus.UNSUPPORTED, None, (), ("Each transshipment leg must carry the complete cargo.",)
            service_quantity = quantity_wmt
            duration = service.delay_hours + quantity_wmt / service.throughput_tonnes_per_day * 24
            if not math.isclose(decision.transfer_duration_hours, duration, rel_tol=1e-9, abs_tol=1e-6):
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Transshipment duration differs from independent calculation.",)
            onward_ready_at = first.arrival_at + timedelta(
                hours=(
                    first.unloading_duration_hours
                    + duration
                    + decision.storage_duration_hours
                    + second.loading_duration_hours
                )
            )
            if second.departure_at < onward_ready_at:
                return FeasibilityStatus.INFEASIBLE, None, (), (
                    "Second leg departs before transfer and storage can finish.",
                )
        if not service.cost_parameters:
            return FeasibilityStatus.INSUFFICIENT_DATA, None, (), ("Transfer service costs are missing.",)
        codes = {charge.cost_code for charge in service.cost_parameters}
        if duration > 0 and not codes.intersection({"transfer", "handling", "lighterage", "transshipment"}):
            return FeasibilityStatus.INSUFFICIENT_DATA, None, (), ("Transfer handling charge is missing.",)
        storage_hours = (
            plan.transshipment_decision.storage_duration_hours
            if plan.transshipment_decision is not None
            else 0.0
        )
        if storage_hours > 0 and "storage" not in codes:
            return FeasibilityStatus.INSUFFICIENT_DATA, None, (), ("Transshipment storage charge is missing.",)
        transfer_quantity_basis = WeightBasis.WMT
        transfer_quantities: dict[str, float] = {}
        for charge in service.cost_parameters:
            denominator = charge.unit_basis.split("/", 1)[1]
            if denominator == "day":
                transfer_quantities[charge.cost_code] = (
                    storage_hours / 24 if charge.cost_code == "storage" else duration / 24
                )
            elif denominator in {"call", "voyage"}:
                transfer_quantities[charge.cost_code] = 1.0
            transfer_lines.append(
                _oracle_rate_line(
                    charge,
                    service_quantity,
                    transfer_quantity_basis,
                    request.cargo.moisture_percent,
                    request.currency,
                    f"transfer:{service.service_id}",
                    transfer_quantities,
                )
            )

    expected_lines: list[OracleCostLine] = list(waiting_costs)
    for leg in plan.legs:
        codes: set[str] = set()
        required = {"freight", "port_charge", "handling"}
        for charge in leg.cost_parameters:
            if charge.cost_code in codes:
                return FeasibilityStatus.UNSUPPORTED, None, (), (f"Duplicate leg cost code {charge.cost_code}.",)
            codes.add(charge.cost_code)
            if charge.cost_code in {"waiting", "demurrage"}:
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Leg waiting/demurrage must be represented by tide decisions.",)
            if charge.cost_code == "freight" and charge.unit_basis != f"{request.currency}/DMT":
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Freight rate must be in currency/DMT.",)
            if charge.cost_code == "port_charge" and charge.unit_basis.split("/", 1)[1] not in {"call", "voyage"}:
                return FeasibilityStatus.UNSUPPORTED, None, (), ("Port charge must be per call or voyage.",)
        if required - codes:
            return FeasibilityStatus.INSUFFICIENT_DATA, None, (), (
                f"Leg {leg.leg_id} missing required costs: {sorted(required - codes)}.",
            )
        for charge in leg.cost_parameters:
            expected_lines.append(
                _oracle_rate_line(
                    charge,
                    leg.cargo_quantity_tonnes,
                    leg.weight_basis,
                    request.cargo.moisture_percent,
                    request.currency,
                    f"leg:{leg.leg_id}",
                    dict(leg.cost_quantities or {}),
                )
            )
    expected_lines.extend(transfer_lines)
    expected_by_key: dict[tuple[str, str | None], OracleCostLine] = {}
    for line in expected_lines:
        key = (line.cost_code, line.scope_id)
        if key in expected_by_key:
            return FeasibilityStatus.UNSUPPORTED, None, (), (f"Duplicate cost scope {key}.",)
        expected_by_key[key] = line
    stored_by_key = {
        (line.cost_code, line.scope_id): line
        for line in (plan.cost_breakdown.lines if plan.cost_breakdown else ())
    }
    if plan.cost_error:
        return FeasibilityStatus.INSUFFICIENT_DATA, None, (), (plan.cost_error,)
    if plan.cost_breakdown is None:
        return FeasibilityStatus.INSUFFICIENT_DATA, None, (), ("Candidate cost breakdown is missing.",)
    if set(stored_by_key) != set(expected_by_key):
        return FeasibilityStatus.UNSUPPORTED, None, (), ("Candidate cost lines do not match independently recomputed scopes.",)
    for key, expected in expected_by_key.items():
        actual = stored_by_key[key]
        if (
            actual.currency != request.currency
            or actual.rate_unit != expected.rate_unit
            or not math.isclose(actual.quantity, expected.quantity, rel_tol=1e-9, abs_tol=1e-7)
            or not math.isclose(actual.unit_rate, expected.rate, rel_tol=1e-9, abs_tol=1e-7)
            or not math.isclose(actual.amount, expected.amount, rel_tol=1e-9, abs_tol=1e-7)
        ):
            return FeasibilityStatus.UNSUPPORTED, None, (), (f"Candidate cost line {key} fails independent arithmetic.",)
    total = sum(line.amount for line in expected_lines)
    if not math.isclose(plan.cost_breakdown.total_amount, total, rel_tol=1e-9, abs_tol=1e-7):
        return FeasibilityStatus.UNSUPPORTED, None, (), ("Candidate objective does not equal independent cost-line sum.",)
    if plan.feasibility_status is not FeasibilityStatus.FEASIBLE:
        reasons.append(
            f"Candidate's declared status {plan.feasibility_status.value} differs from independent feasible status."
        )
        return plan.feasibility_status, None, (), tuple(reasons)
    return FeasibilityStatus.FEASIBLE, total, tuple(expected_lines), ()


def enumerate_transportation_plans(
    request: TransportationOptimizationInput,
    *,
    relative_tolerance: float = 1e-9,
    absolute_tolerance: float = 1e-7,
) -> TransportationOracleResult:
    """Independently re-evaluate complete plans and exhaustively enumerate the optimum."""
    identifiers = [plan.candidate_id for plan in request.candidate_plans]
    if len(identifiers) != len(set(identifiers)):
        evaluations = tuple(
            TransportationOracleEvaluation(
                plan.candidate_id,
                FeasibilityStatus.UNSUPPORTED,
                None,
                (),
                ("Duplicate candidate identifier.",),
            )
            for plan in request.candidate_plans
        )
        return TransportationOracleResult(
            SolverStatus.INVALID_INPUT, None, (), (), evaluations
        )
    evaluations: list[TransportationOracleEvaluation] = []
    feasible: list[tuple[str, float]] = []
    for plan in request.candidate_plans:
        try:
            status, amount, lines, reasons = _oracle_complete_plan(plan, request)
        except (ValueError, TypeError, AttributeError) as error:
            status, amount, lines, reasons = (
                FeasibilityStatus.INSUFFICIENT_DATA,
                None,
                (),
                (f"Independent validation could not resolve input: {error}",),
            )
        evaluations.append(
            TransportationOracleEvaluation(
                plan.candidate_id,
                status,
                amount,
                lines,
                reasons,
            )
        )
        if status is FeasibilityStatus.FEASIBLE and amount is not None:
            feasible.append((plan.candidate_id, amount))
    if not request.candidate_plans:
        status, best, optimal = SolverStatus.INVALID_INPUT, None, ()
    elif not feasible:
        states = {item.feasibility for item in evaluations}
        if FeasibilityStatus.UNSUPPORTED in states:
            status = SolverStatus.UNSUPPORTED
        elif FeasibilityStatus.INSUFFICIENT_DATA in states:
            status = SolverStatus.INSUFFICIENT_DATA
        elif states == {FeasibilityStatus.INFEASIBLE}:
            status = SolverStatus.INFEASIBLE
        else:
            status = SolverStatus.INSUFFICIENT_DATA
        best, optimal = None, ()
    else:
        status = SolverStatus.OPTIMAL
        best = min(amount for _, amount in feasible)
        optimal = tuple(
            sorted(
                identifier
                for identifier, amount in feasible
                if math.isclose(
                    amount,
                    best,
                    rel_tol=relative_tolerance,
                    abs_tol=absolute_tolerance,
                )
            )
        )
    return TransportationOracleResult(
        status,
        best,
        tuple(sorted(identifier for identifier, _ in feasible)),
        optimal,
        tuple(evaluations),
    )


def verify_transportation_result(
    request: TransportationOptimizationInput,
    result: TransportationOptimizationResult,
    *,
    relative_tolerance: float = 1e-9,
    absolute_tolerance: float = 1e-7,
) -> TransportationOracleComparison:
    oracle = enumerate_transportation_plans(
        request,
        relative_tolerance=relative_tolerance,
        absolute_tolerance=absolute_tolerance,
    )
    mismatches: list[str] = []
    if tuple(sorted(result.feasible_candidate_ids)) != oracle.feasible_candidate_ids:
        mismatches.append("Solver and independent oracle feasible candidate sets differ.")
    if oracle.objective_value is None:
        if result.objective_value is not None or result.selected_plan is not None:
            mismatches.append("Solver selected a plan although the oracle found no complete plan.")
        if result.status is not oracle.status:
            mismatches.append(
                f"Solver status {result.status.value} differs from oracle {oracle.status.value}."
            )
    else:
        if result.status is not SolverStatus.OPTIMAL:
            mismatches.append("Solver did not certify an optimal complete plan.")
        if result.objective_value is None or not math.isclose(
            result.objective_value,
            oracle.objective_value,
            rel_tol=relative_tolerance,
            abs_tol=absolute_tolerance,
        ):
            mismatches.append("Solver objective differs from independent enumeration.")
        if (
            result.selected_plan is None
            or result.selected_plan.candidate_id not in oracle.optimal_candidate_ids
        ):
            mismatches.append("Solver-selected plan is not oracle-optimal.")
    return TransportationOracleComparison(not mismatches, tuple(mismatches), oracle)


@dataclass(frozen=True)
class ForecastCostOracleVerification:
    dmt_quantity: float
    q10_freight_cost: float
    q50_freight_cost: float
    q90_freight_cost: float
    non_freight_cost: float
    q10_total: float
    q50_total: float
    q90_total: float
    q50_minimum_verified: bool
    mismatches: tuple[str, ...]


def verify_forecast_cost_arithmetic(
    cargo: CargoRequest,
    forecast: CalibratedForecast,
    non_freight_breakdown,
    q50_based_total: float,
) -> ForecastCostOracleVerification:
    """Independently recompute DMT freight and three illustrative totals."""
    mismatches: list[str] = []
    if cargo.weight_basis is WeightBasis.DMT:
        dmt = cargo.quantity_tonnes
    else:
        if cargo.moisture_percent is None:
            return ForecastCostOracleVerification(
                dmt_quantity=0.0,
                q10_freight_cost=0.0,
                q50_freight_cost=0.0,
                q90_freight_cost=0.0,
                non_freight_cost=0.0,
                q10_total=0.0,
                q50_total=0.0,
                q90_total=0.0,
                q50_minimum_verified=False,
                mismatches=("WMT cargo requires explicit moisture before DMT conversion.",),
            )
        dmt = cargo.quantity_tonnes * (1.0 - cargo.moisture_percent / 100.0)
    if forecast.rate_unit != "USD/DMT" or forecast.currency != "USD":
        mismatches.append("Forecast rate unit/currency is not USD/DMT.")
    freight = {
        "q10": dmt * float(forecast.q10_calibrated),
        "q50": dmt * float(forecast.q50),
        "q90": dmt * float(forecast.q90_calibrated),
    }
    non_freight = sum(
        line.amount
        for line in non_freight_breakdown.lines
        if line.cost_code != "freight"
    )
    totals = {
        name: non_freight + amount
        for name, amount in freight.items()
    }
    if not math.isclose(q50_based_total, totals["q50"], rel_tol=1e-9, abs_tol=1e-7):
        mismatches.append("Q50-based total differs from independent DMT arithmetic.")
    q50_minimum_verified = not mismatches
    return ForecastCostOracleVerification(
        dmt_quantity=dmt,
        q10_freight_cost=freight["q10"],
        q50_freight_cost=freight["q50"],
        q90_freight_cost=freight["q90"],
        non_freight_cost=non_freight,
        q10_total=totals["q10"],
        q50_total=totals["q50"],
        q90_total=totals["q90"],
        q50_minimum_verified=q50_minimum_verified,
        mismatches=tuple(mismatches),
    )


@dataclass(frozen=True)
class StochasticOracleResult:
    verified: bool
    eligible_candidate_ids: tuple[str, ...]
    optimal_candidate_ids: tuple[str, ...]
    objective_value: float | None
    selected_candidate_id: str | None
    mismatches: tuple[str, ...]
    recalculated_joint_probabilities: tuple[tuple[str, float], ...]


def enumerate_stochastic_candidates(
    request,
) -> StochasticOracleResult:
    """Independent bounded stochastic enumeration for precomputed complete candidates."""
    mismatches: list[str] = []
    freight_weights = [
        scenario.probability_weight
        for scenario in getattr(request, "freight_scenarios", ())
    ]
    joint_weights = [
        scenario.probability_weight
        for scenario in getattr(request, "joint_scenarios", ())
    ]
    if not math.isclose(sum(freight_weights), 1.0, rel_tol=0.0, abs_tol=1e-9):
        mismatches.append("Freight probability weights do not sum to one.")
    if joint_weights and not math.isclose(sum(joint_weights), 1.0, rel_tol=0.0, abs_tol=1e-9):
        mismatches.append("Joint probability weights do not sum to one.")

    recalculated: list[tuple[str, float]] = []
    joint_scenarios = getattr(request, "joint_scenarios", ())
    for joint in joint_scenarios:
        if getattr(joint.dependence_policy, "value", str(joint.dependence_policy)) == "independence":
            recomputed = (
                joint.freight_scenario.probability_weight
                * joint.congestion_scenario.probability_weight
            )
        else:
            recomputed = joint.probability_weight
        recalculated.append((joint.joint_scenario_id, recomputed))
        if not math.isclose(recomputed, joint.probability_weight, rel_tol=1e-9, abs_tol=1e-9):
            mismatches.append(
                f"Joint probability mismatch for {joint.joint_scenario_id}."
            )

    eligible: list[object] = []
    candidates = getattr(request, "candidate_plans", ())
    for candidate in candidates:
        if not hasattr(candidate, "cost_breakdown"):
            mismatches.append(f"{getattr(candidate, 'candidate_id', '?')} lacks cost breakdown.")
            continue
        cost_breakdown = candidate.cost_breakdown
        candidate_valid = True
        recalculated_expected = sum(
            cost.probability_weight * cost.total_cost
            for cost in cost_breakdown.scenario_costs
        )
        recalculated_freight = sum(
            cost.probability_weight * cost.freight_cost
            for cost in cost_breakdown.scenario_costs
        )
        recalculated_demurrage = sum(
            cost.probability_weight * cost.demurrage_cost
            for cost in cost_breakdown.scenario_costs
        )
        for cost in cost_breakdown.scenario_costs:
            component_total = (
                cost.freight_cost
                + cost.port_charges
                + cost.handling_cost
                + cost.tidal_waiting_cost
                + cost.congestion_waiting_cost
                + cost.demurrage_cost
                + cost.lighterage_cost
                + cost.transshipment_cost
                + cost.onward_delivery_cost
                + cost.other_cost
            )
            if not math.isclose(
                component_total,
                cost.total_cost,
                rel_tol=1e-9,
                abs_tol=1e-8,
            ):
                candidate_valid = False
                mismatches.append(
                    f"Candidate {candidate.candidate_id} scenario {cost.scenario_id} has inconsistent component total."
                )
        if not math.isclose(
            recalculated_expected,
            cost_breakdown.expected_total_cost,
            rel_tol=1e-9,
            abs_tol=1e-8,
        ):
            candidate_valid = False
            mismatches.append(
                f"Candidate {candidate.candidate_id} has forged expected total cost."
            )
        if not math.isclose(
            recalculated_freight,
            cost_breakdown.expected_freight_cost,
            rel_tol=1e-9,
            abs_tol=1e-8,
        ):
            candidate_valid = False
            mismatches.append(
                f"Candidate {candidate.candidate_id} has forged expected freight cost."
            )
        if not math.isclose(
            recalculated_demurrage,
            cost_breakdown.expected_demurrage,
            rel_tol=1e-9,
            abs_tol=1e-8,
        ):
            candidate_valid = False
            mismatches.append(
                f"Candidate {candidate.candidate_id} has forged expected demurrage."
            )
        for cost in cost_breakdown.scenario_costs:
            if cost.probability_weight > 0 and not cost.feasible:
                candidate_valid = False
                if candidate.feasibility_status is FeasibilityStatus.FEASIBLE:
                    mismatches.append(
                        f"Candidate {candidate.candidate_id} has infeasible positive-probability scenario {cost.scenario_id}."
                    )
        if (
            candidate_valid
            and getattr(candidate, "feasibility_status", None) is FeasibilityStatus.FEASIBLE
        ):
            eligible.append(candidate)

    objectives = {
        candidate.candidate_id: candidate.cost_breakdown.expected_total_cost
        for candidate in eligible
    }
    if not objectives:
        return StochasticOracleResult(
            verified=not mismatches,
            eligible_candidate_ids=tuple(),
            optimal_candidate_ids=tuple(),
            objective_value=None,
            selected_candidate_id=None,
            mismatches=tuple(mismatches),
            recalculated_joint_probabilities=tuple(recalculated),
        )
    minimum = min(objectives.values())
    optimal_ids = tuple(
        sorted(
            candidate_id
            for candidate_id, objective in objectives.items()
            if math.isclose(objective, minimum, rel_tol=1e-9, abs_tol=1e-8)
        )
    )
    return StochasticOracleResult(
        verified=not mismatches,
        eligible_candidate_ids=tuple(sorted(objectives)),
        optimal_candidate_ids=optimal_ids,
        objective_value=minimum,
        selected_candidate_id=optimal_ids[0],
        mismatches=tuple(mismatches),
        recalculated_joint_probabilities=tuple(recalculated),
    )


def verify_stochastic_milp_result(request, result) -> StochasticOracleResult:
    oracle = enumerate_stochastic_candidates(request)
    mismatches = list(oracle.mismatches)
    selected_id = (
        result.selected_plan.candidate_id
        if result.selected_plan is not None
        else None
    )
    if selected_id != oracle.selected_candidate_id:
        mismatches.append("Selected stochastic plan differs from the independent oracle.")
    if result.objective_value is not None and oracle.objective_value is not None:
        if not math.isclose(
            result.objective_value,
            oracle.objective_value,
            rel_tol=1e-9,
            abs_tol=1e-8,
        ):
            mismatches.append("Stochastic objective differs from the independent oracle.")
    result_ids = tuple(sorted(result.equivalent_optimal_candidate_ids))
    if result_ids != tuple(sorted(oracle.optimal_candidate_ids)):
        mismatches.append("Equivalent stochastic optimum set differs from the oracle.")
    return StochasticOracleResult(
        verified=not mismatches,
        eligible_candidate_ids=oracle.eligible_candidate_ids,
        optimal_candidate_ids=oracle.optimal_candidate_ids,
        objective_value=oracle.objective_value,
        selected_candidate_id=oracle.selected_candidate_id,
        mismatches=tuple(mismatches),
        recalculated_joint_probabilities=oracle.recalculated_joint_probabilities,
    )
