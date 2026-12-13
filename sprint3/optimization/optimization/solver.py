"""Deterministic direct-shipping MILP using the explicitly requested SCIP backend."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
import math
from time import monotonic
from typing import TYPE_CHECKING, Mapping, Sequence

from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.optimization.cost_and_uncertainty.cost_calculator import (
    MissingCostDataError,
    calculate_direct_cost_breakdown,
)
from sprint3.optimization.cargo_request.schemas import (
    CandidateCostInput,
    CandidatePlan,
    CargoRequest,
    CostBreakdown,
    DataClassification,
    DataStatus,
    DeterministicOptimizationInput,
    FeasibilityResult,
    FeasibilityStatus,
    MissingRequiredDataError,
    OptimizationDecision,
    OptimizationResult,
    PortConstraint,
    SolverStatus,
    TideWindow,
    MultiLegTransportationPlan,
    TransportationOptimizationInput,
    TransportationOptimizationResult,
    HandlingMode,
    ValidationMode,
    VesselSpec,
)

if TYPE_CHECKING:
    from ortools.linear_solver import pywraplp


class ScipUnavailableError(RuntimeError):
    """Raised rather than substituting a different solver backend."""


def create_scip_solver() -> pywraplp.Solver:
    """Create an OR-Tools MPSolver backed specifically by SCIP."""
    try:
        from ortools.linear_solver import pywraplp
    except ImportError as error:
        raise ScipUnavailableError(
            "OR-Tools is unavailable; install the pinned Sprint 3 requirements."
        ) from error

    solver = pywraplp.Solver.CreateSolver("SCIP")
    if solver is None:
        raise ScipUnavailableError(
            "The installed OR-Tools build does not expose the SCIP backend."
        )
    return solver


def direct_candidate_id(feasibility: FeasibilityResult) -> str:
    """Return a stable key for the specific vessel/port/berth/tide option."""
    return "|".join(
        (
            feasibility.vessel_id,
            feasibility.port_id,
            feasibility.berth_id or "no-berth",
            feasibility.tide_window_id or "no-tide",
            feasibility.handling_mode.value,
        )
    )


def _record_classification(
    vessel: VesselSpec,
    port: PortConstraint,
    tide_window: TideWindow | None,
    cost_input: CandidateCostInput | None,
) -> DataClassification:
    records = [vessel, port]
    if port.berth is not None:
        records.append(port.berth)
    if tide_window is not None:
        records.append(tide_window)
    provenances = [record.provenance for record in records]
    tags = [record.source_tag for record in records]
    verifications = [record.verification_status for record in records]
    if cost_input is not None:
        provenances.extend(charge.provenance for charge in cost_input.charges)
        tags.extend(charge.source_tag for charge in cost_input.charges)
        verifications.extend(
            charge.verification_status for charge in cost_input.charges
        )
    if all(
        provenance.data_status is DataStatus.VERIFIED
        and tag == "verified"
        and verification == "verified"
        for provenance, tag, verification in zip(
            provenances, tags, verifications, strict=True
        )
    ):
        return DataClassification.OPERATIONAL
    if all(
        provenance.data_status is DataStatus.ASSUMED
        and tag == "synthetic"
        and verification.startswith("synthetic_")
        for provenance, tag, verification in zip(
            provenances, tags, verifications, strict=True
        )
    ):
        return DataClassification.SYNTHETIC
    return DataClassification.RESEARCH


def prepare_direct_candidate_plans(
    cargo: CargoRequest,
    candidate_vessels: Sequence[VesselSpec],
    candidate_ports: Sequence[PortConstraint],
    cost_inputs: Mapping[str, CandidateCostInput],
    *,
    evaluation_date: date,
    validation_mode: ValidationMode = ValidationMode.DEVELOPMENT,
    tide_windows: Sequence[TideWindow] = (),
    currency: str = "USD",
) -> tuple[CandidatePlan, ...]:
    """Evaluate every direct option and attach sourced candidate-specific costs."""
    feasibility_results = evaluate_candidate_feasibility(
        cargo,
        candidate_vessels,
        candidate_ports,
        evaluation_date=evaluation_date,
        validation_mode=validation_mode,
        tide_windows=tide_windows,
    )
    vessel_by_id = {vessel.vessel_id: vessel for vessel in candidate_vessels}
    port_by_id = {port.port_id: port for port in candidate_ports}
    tide_by_id = {window.window_id: window for window in tide_windows}
    known_ids = {direct_candidate_id(result) for result in feasibility_results}
    unknown_ids = sorted(set(cost_inputs) - known_ids)
    if unknown_ids:
        raise ValueError(f"Cost inputs reference unknown candidates: {unknown_ids}")

    plans: list[CandidatePlan] = []
    for feasibility in feasibility_results:
        candidate_id = direct_candidate_id(feasibility)
        vessel = vessel_by_id[feasibility.vessel_id]
        port = port_by_id[feasibility.port_id]
        tide_window = (
            tide_by_id[feasibility.tide_window_id]
            if feasibility.tide_window_id is not None
            else None
        )
        cost_input = cost_inputs.get(candidate_id)
        breakdown: CostBreakdown | None = None
        cost_error: str | None = None
        if feasibility.status is FeasibilityStatus.FEASIBLE:
            if cost_input is None:
                cost_error = "Missing candidate-specific cost input."
            else:
                try:
                    breakdown = calculate_direct_cost_breakdown(
                        cargo, cost_input, currency=currency
                    )
                except (MissingCostDataError, MissingRequiredDataError) as error:
                    cost_error = str(error)
        plans.append(
            CandidatePlan(
                candidate_id=candidate_id,
                cargo=cargo,
                vessel=vessel,
                port=port,
                tide_window=tide_window,
                physical_feasibility=feasibility,
                cost_input=cost_input,
                cost_breakdown=breakdown,
                cost_error=cost_error,
                classification=_record_classification(
                    vessel, port, tide_window, cost_input
                ),
            )
        )
    return tuple(plans)


def _reason_list(plan: CandidatePlan) -> list[str]:
    reasons = list(plan.physical_feasibility.rejection_reasons)
    if plan.physical_feasibility.status is not FeasibilityStatus.FEASIBLE and not reasons:
        reasons.append(
            f"Physical feasibility status is {plan.physical_feasibility.status.value}."
        )
    if plan.cost_error:
        reasons.append(plan.cost_error)
    return reasons


def _is_operational(plan: CandidatePlan) -> bool:
    records = [plan.vessel, plan.port]
    if plan.port.berth is not None:
        records.append(plan.port.berth)
    if plan.tide_window is not None:
        records.append(plan.tide_window)
    if plan.cost_input is not None:
        records.extend(plan.cost_input.charges)
    return all(
        record.provenance.data_status is DataStatus.VERIFIED
        and record.verification_status == "verified"
        and record.source_tag == "verified"
        and record.provenance.effective_from is not None
        and record.provenance.effective_to is not None
        for record in records
    )


def _sources_valid_for_request(
    plan: CandidatePlan,
    request: DeterministicOptimizationInput,
) -> tuple[bool, str | None]:
    records = [plan.vessel, plan.port]
    if plan.port.berth is not None:
        records.append(plan.port.berth)
    if plan.tide_window is not None:
        records.append(plan.tide_window)
    if plan.cost_input is not None:
        records.extend(plan.cost_input.charges)
    for record in records:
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
            eligible = verified
            if (
                provenance.effective_from is None
                or provenance.effective_to is None
            ):
                return False, "Operational source records require effective dates."
        else:
            eligible = verified or synthetic
        if not eligible:
            return False, "Candidate contains a source unsupported in this validation mode."
        if (
            provenance.effective_from is not None
            and request.evaluation_date < provenance.effective_from
        ) or (
            provenance.effective_to is not None
            and request.evaluation_date > provenance.effective_to
        ):
            return False, "Candidate contains a source not effective on evaluation_date."
    return True, None


def _revalidate_physical_plan(
    plan: CandidatePlan,
    request: DeterministicOptimizationInput,
) -> FeasibilityResult:
    actual_results = evaluate_candidate_feasibility(
        request.cargo,
        (plan.vessel,),
        (plan.port,),
        evaluation_date=request.evaluation_date,
        validation_mode=request.validation_mode,
        tide_windows=(plan.tide_window,) if plan.tide_window is not None else (),
    )
    matching = next(
        (
            result
            for result in actual_results
            if result.tide_window_id
            == (plan.tide_window.window_id if plan.tide_window is not None else None)
        ),
        None,
    )
    if matching is None:
        raise ValueError(
            f"Candidate {plan.candidate_id} does not match an evaluated tide option."
        )
    if direct_candidate_id(matching) != plan.candidate_id:
        raise ValueError(
            f"Candidate ID {plan.candidate_id} does not match its physical option."
        )
    return matching


def _solver_status(status: int, solver: pywraplp.Solver) -> SolverStatus:
    if status == solver.OPTIMAL:
        return SolverStatus.OPTIMAL
    if status == solver.FEASIBLE:
        return SolverStatus.FEASIBLE
    if status == solver.INFEASIBLE:
        return SolverStatus.INFEASIBLE
    if status == solver.MODEL_INVALID:
        return SolverStatus.INVALID_INPUT
    if status == solver.NOT_SOLVED:
        return SolverStatus.NOT_SOLVED
    return SolverStatus.NOT_SOLVED


def _rejected_only_status(
    plans: Sequence[CandidatePlan],
    request: DeterministicOptimizationInput,
    rejection_statuses: Mapping[str, FeasibilityStatus],
) -> SolverStatus:
    if not plans:
        return SolverStatus.INVALID_INPUT
    if request.validation_mode is ValidationMode.OPERATIONAL and all(
        plan.classification is not DataClassification.OPERATIONAL for plan in plans
    ):
        return SolverStatus.UNSUPPORTED
    statuses = {
        rejection_statuses.get(plan.candidate_id, plan.physical_feasibility.status)
        for plan in plans
    }
    if statuses == {FeasibilityStatus.INFEASIBLE}:
        return SolverStatus.INFEASIBLE
    if FeasibilityStatus.UNSUPPORTED in statuses:
        return SolverStatus.UNSUPPORTED
    return SolverStatus.INSUFFICIENT_DATA


def _decision(plan: CandidatePlan, cost: CostBreakdown) -> OptimizationDecision:
    return OptimizationDecision(
        candidate_id=plan.candidate_id,
        vessel_id=plan.vessel.vessel_id,
        vessel_class=plan.vessel.vessel_class,
        port_id=plan.port.port_id,
        berth_id=plan.berth_id,
        cargo_quantity_tonnes=plan.cargo.quantity_tonnes,
        cargo_basis=plan.cargo.weight_basis,
        total_cost=cost.total_amount,
        currency=cost.currency,
        cost_breakdown=cost,
        physical_feasibility=plan.physical_feasibility,
        provenance=plan.source_provenance,
        classification=plan.classification,
    )


def solve_deterministic(
    request: DeterministicOptimizationInput,
    *,
    relative_tolerance: float = 1e-9,
    absolute_tolerance: float = 1e-7,
) -> OptimizationResult:
    """Minimize direct-shipping cost with exactly one binary per eligible plan."""
    if (
        not math.isfinite(relative_tolerance)
        or relative_tolerance < 0
        or not math.isfinite(absolute_tolerance)
        or absolute_tolerance < 0
    ):
        raise ValueError("Solver tolerances must be finite and nonnegative.")

    all_plans: list[CandidatePlan] = []
    eligible: list[tuple[CandidatePlan, CostBreakdown]] = []
    rejection_reasons: dict[str, list[str]] = {}
    rejection_statuses: dict[str, FeasibilityStatus] = {}
    seen_ids: set[str] = set()
    invalid_ids: list[str] = []

    for plan in request.candidate_plans:
        if plan.candidate_id in seen_ids:
            invalid_ids.append(plan.candidate_id)
            continue
        seen_ids.add(plan.candidate_id)
        if plan.cargo != request.cargo:
            invalid_ids.append(plan.candidate_id)
            continue
        try:
            feasibility = _revalidate_physical_plan(plan, request)
        except ValueError as error:
            invalid_ids.append(plan.candidate_id)
            rejection_reasons[plan.candidate_id] = [str(error)]
            all_plans.append(plan)
            continue
        plan = replace(
            plan,
            physical_feasibility=feasibility,
            classification=_record_classification(
                plan.vessel, plan.port, plan.tide_window, plan.cost_input
            ),
        )
        if (
            plan.physical_feasibility.status is not FeasibilityStatus.FEASIBLE
        ):
            all_plans.append(plan)
            rejection_reasons[plan.candidate_id] = _reason_list(plan)
            rejection_statuses[plan.candidate_id] = plan.physical_feasibility.status
            continue
        sources_valid, source_error = _sources_valid_for_request(plan, request)
        if not sources_valid or (
            request.validation_mode is ValidationMode.OPERATIONAL
            and not _is_operational(plan)
        ):
            all_plans.append(plan)
            rejection_reasons[plan.candidate_id] = [source_error or (
                "Operational mode accepts only verified, effective-dated records."
            )]
            rejection_statuses[plan.candidate_id] = FeasibilityStatus.UNSUPPORTED
            continue
        if plan.cost_input is None:
            all_plans.append(plan)
            rejection_reasons[plan.candidate_id] = ["Missing candidate cost input."]
            rejection_statuses[plan.candidate_id] = FeasibilityStatus.INSUFFICIENT_DATA
            continue
        try:
            breakdown = calculate_direct_cost_breakdown(
                request.cargo,
                plan.cost_input,
                currency=request.currency,
            )
        except (MissingCostDataError, MissingRequiredDataError) as error:
            plan = replace(plan, cost_breakdown=None, cost_error=str(error))
            all_plans.append(plan)
            rejection_reasons[plan.candidate_id] = [str(error)]
            rejection_statuses[plan.candidate_id] = FeasibilityStatus.INSUFFICIENT_DATA
            continue
        except ValueError as error:
            invalid_ids.append(plan.candidate_id)
            rejection_reasons[plan.candidate_id] = [str(error)]
            rejection_statuses[plan.candidate_id] = FeasibilityStatus.UNSUPPORTED
            all_plans.append(plan)
            continue
        plan = replace(plan, cost_breakdown=breakdown, cost_error=None)
        all_plans.append(plan)
        eligible.append((plan, breakdown))

    if invalid_ids:
        return OptimizationResult(
            status=SolverStatus.INVALID_INPUT,
            solver_name="SCIP",
            solver_version=None,
            objective_value=None,
            currency=request.currency,
            solve_duration_seconds=0.0,
            evaluated_candidates=len(request.candidate_plans),
            feasible_candidates=0,
            rejected_candidates=tuple(all_plans),
            variable_count=0,
            constraint_count=0,
            objective_bound=None,
            optimality_gap=None,
            selected_plan=None,
            feasible_candidate_ids=(),
            candidate_plans=tuple(all_plans),
            equivalent_optimal_candidate_ids=(),
            diagnostics={
                "reason": "Candidate identifiers must be unique and candidate cargo must match.",
                "invalid_candidate_ids": tuple(invalid_ids),
                "candidate_rejection_reasons": rejection_reasons,
            },
        )


    if not eligible:
        status = _rejected_only_status(all_plans, request, rejection_statuses)
        return OptimizationResult(
            status=status,
            solver_name="SCIP",
            solver_version=None,
            objective_value=None,
            currency=request.currency,
            solve_duration_seconds=0.0,
            evaluated_candidates=len(request.candidate_plans),
            feasible_candidates=0,
            rejected_candidates=tuple(all_plans),
            variable_count=0,
            constraint_count=0,
            objective_bound=None,
            optimality_gap=None,
            selected_plan=None,
            feasible_candidate_ids=(),
            candidate_plans=tuple(all_plans),
            equivalent_optimal_candidate_ids=(),
            diagnostics={
                "reason": (
                    "No candidate plans were supplied."
                    if not all_plans
                    else "No candidate has both physical feasibility and complete direct cost data."
                ),
                "candidate_rejection_reasons": rejection_reasons,
            },
        )

    try:
        solver = create_scip_solver()
    except ScipUnavailableError as error:
        return OptimizationResult(
            status=SolverStatus.SOLVER_UNAVAILABLE,
            solver_name="SCIP",
            solver_version=None,
            objective_value=None,
            currency=request.currency,
            solve_duration_seconds=0.0,
            evaluated_candidates=len(request.candidate_plans),
            feasible_candidates=len(eligible),
            rejected_candidates=tuple(
                plan for plan in all_plans if plan not in [item[0] for item in eligible]
            ),
            variable_count=0,
            constraint_count=0,
            objective_bound=None,
            optimality_gap=None,
            selected_plan=None,
            feasible_candidate_ids=tuple(
                plan.candidate_id for plan, _ in eligible
            ),
            candidate_plans=tuple(all_plans),
            equivalent_optimal_candidate_ids=(),
            diagnostics={
                "reason": str(error),
                "candidate_rejection_reasons": rejection_reasons,
            },
        )

    variables = [solver.BoolVar(f"candidate_{index}") for index in range(len(eligible))]
    exactly_one = solver.Constraint(1, 1, "select_exactly_one_candidate")
    objective = solver.Objective()
    for variable, (_, breakdown) in zip(variables, eligible, strict=True):
        exactly_one.SetCoefficient(variable, 1)
        objective.SetCoefficient(variable, breakdown.total_amount)
    objective.SetMinimization()

    started = monotonic()
    raw_status = solver.Solve()
    duration = monotonic() - started
    status = _solver_status(raw_status, solver)
    version = solver.SolverVersion()

    selected_plan: OptimizationDecision | None = None
    objective_value: float | None = None
    objective_bound: float | None = None
    optimality_gap: float | None = None
    equivalent_ids: tuple[str, ...] = ()
    if status in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE}:
        solved = [
            (plan, cost)
            for variable, (plan, cost) in zip(variables, eligible, strict=True)
            if variable.solution_value() > 0.5
        ]
        if not solved:
            status = SolverStatus.NOT_SOLVED
        else:
            selected_plan, selected_cost = solved[0]
            objective_value = selected_cost.total_amount
            if status is SolverStatus.OPTIMAL:
                equivalent = [
                    plan.candidate_id
                    for plan, cost in eligible
                    if math.isclose(
                        cost.total_amount,
                        objective_value,
                        rel_tol=relative_tolerance,
                        abs_tol=absolute_tolerance,
                    )
                ]
                equivalent_ids = tuple(sorted(equivalent))
                if equivalent_ids:
                    selected_id = equivalent_ids[0]
                    selected_plan, selected_cost = next(
                        (plan, cost)
                        for plan, cost in eligible
                        if plan.candidate_id == selected_id
                    )
                    objective_value = selected_cost.total_amount
            selected_plan = _decision(selected_plan, selected_cost)
            objective_bound = objective.BestBound()
            if objective_value != 0:
                optimality_gap = max(
                    0.0,
                    (objective_value - objective_bound) / abs(objective_value),
                )
            elif math.isclose(objective_bound, 0.0, abs_tol=absolute_tolerance):
                optimality_gap = 0.0

    rejected_ids = set(rejection_reasons)
    rejected = tuple(plan for plan in all_plans if plan.candidate_id in rejected_ids)
    return OptimizationResult(
        status=status,
        solver_name="SCIP",
        solver_version=version,
        objective_value=objective_value,
        currency=request.currency,
        solve_duration_seconds=duration,
        evaluated_candidates=len(request.candidate_plans),
        feasible_candidates=len(eligible),
        rejected_candidates=rejected,
        variable_count=len(variables),
        constraint_count=1,
        objective_bound=objective_bound,
        optimality_gap=optimality_gap,
        selected_plan=selected_plan,
        feasible_candidate_ids=tuple(plan.candidate_id for plan, _ in eligible),
        candidate_plans=tuple(all_plans),
        equivalent_optimal_candidate_ids=equivalent_ids,
        diagnostics={
            "raw_solver_status": raw_status,
            "candidate_rejection_reasons": rejection_reasons,
            "tie_break": "lexicographically smallest candidate_id among equivalent optima",
            "exactly_one_constraint": "sum(candidate binaries) = 1",
        },
    )


def _transportation_source_records(
        plan: MultiLegTransportationPlan,
) -> tuple[tuple[object, str, str], ...]:
        records: list[tuple[object, str, str]] = []
        for leg in plan.legs:
            for record in (leg.vessel, leg.origin, leg.destination):
                records.append((record.provenance, record.verification_status, record.source_tag))
            for port in (leg.origin, leg.destination):
                if port.berth is not None:
                    berth = port.berth
                    records.append((berth.provenance, berth.verification_status, berth.source_tag))
            for charge in leg.cost_parameters:
                records.append((charge.provenance, charge.verification_status, charge.source_tag))
            for slot in (leg.origin_tide_slot, leg.destination_tide_slot):
                if slot is not None:
                    window = slot.window
                    records.append((window.provenance, window.verification_status, window.source_tag))
        if plan.transfer_service is not None:
            service = plan.transfer_service
            records.append((service.provenance, service.verification_status, service.source_tag))
            records.extend(
                (charge.provenance, charge.verification_status, charge.source_tag)
                for charge in service.cost_parameters
            )
        for decision in plan.waiting_decisions:
            window = decision.tide_slot.window
            records.append((window.provenance, window.verification_status, window.source_tag))
            if decision.cost_breakdown is not None:
                records.extend(
                    (line.provenance, line.verification_status, line.source_tag)
                    for line in decision.cost_breakdown.lines
                )
        if plan.cost_breakdown is not None:
            records.extend(
                (line.provenance, line.verification_status, line.source_tag)
                for line in plan.cost_breakdown.lines
            )
        return tuple(records)


def _transportation_sources_valid(
        plan: MultiLegTransportationPlan,
        request: TransportationOptimizationInput,
) -> tuple[bool, DataClassification, str | None]:
        records = _transportation_source_records(plan)
        if not records:
            return False, DataClassification.RESEARCH, "Candidate has no traceable source records."
        all_verified = True
        all_synthetic = True
        for provenance, verification_status, source_tag in records:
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
            all_verified = all_verified and verified
            all_synthetic = all_synthetic and synthetic
            if request.validation_mode is ValidationMode.OPERATIONAL:
                if not verified:
                    return (
                        False,
                        DataClassification.RESEARCH,
                        "Operational mode accepts only verified source records.",
                    )
                if (
                    provenance.effective_from is None
                    or provenance.effective_to is None
                ):
                    return (
                        False,
                        DataClassification.RESEARCH,
                        "Operational source records require bounded effective dates.",
                    )
            elif not (verified or synthetic):
                return (
                    False,
                    DataClassification.RESEARCH,
                    "Development mode accepts verified or explicitly synthetic source records only.",
                )
            if (
                provenance.effective_from is not None
                and request.evaluation_date < provenance.effective_from
            ) or (
                provenance.effective_to is not None
                and request.evaluation_date > provenance.effective_to
            ):
                return (
                    False,
                    DataClassification.RESEARCH,
                    "A source record is not effective on the evaluation date.",
                )
        classification = (
            DataClassification.OPERATIONAL
            if all_verified
            else DataClassification.SYNTHETIC
            if all_synthetic
            else DataClassification.RESEARCH
        )
        return True, classification, None


def _transportation_plan_reasons(
        plan: MultiLegTransportationPlan,
        request: TransportationOptimizationInput,
) -> tuple[FeasibilityStatus | None, tuple[str, ...]]:
        reasons: list[str] = []
        status: FeasibilityStatus | None = None
        if plan.cargo != request.cargo:
            return FeasibilityStatus.UNSUPPORTED, ("Candidate cargo does not match request.",)
        if plan.feasibility_status is not FeasibilityStatus.FEASIBLE:
            status = plan.feasibility_status
            reasons.extend(plan.rejection_reasons or (f"Candidate status is {status.value}.",))
        for leg in plan.legs:
            for port, slot in (
                (leg.origin, leg.origin_tide_slot),
                (leg.destination, leg.destination_tide_slot),
            ):
                if port.requires_tide_window is not True:
                    continue
                if slot is None:
                    status = FeasibilityStatus.INSUFFICIENT_DATA
                    reasons.append(
                        f"Required tide slot is missing for port {port.port_id} on leg {leg.leg_id}."
                    )
                    continue
                decision = next(
                    (
                        item
                        for item in plan.waiting_decisions
                        if item.vessel_id == leg.vessel.vessel_id
                        and item.port_id == port.port_id
                        and item.tide_slot.slot_id == slot.slot_id
                    ),
                    None,
                )
                if decision is None:
                    status = FeasibilityStatus.INSUFFICIENT_DATA
                    reasons.append(
                        f"No evaluated tide/wait decision is supplied for leg {leg.leg_id}, port {port.port_id}."
                    )
                elif decision.feasibility_status is not FeasibilityStatus.FEASIBLE:
                    status = decision.feasibility_status
                    reasons.extend(
                        decision.rejection_reasons
                        or (f"Tide/wait decision is not feasible for leg {leg.leg_id}.",)
                    )
                elif decision.estimated_arrival_at != leg.arrival_at:
                    status = FeasibilityStatus.UNSUPPORTED
                    reasons.append(
                        f"Tide ETA does not match the explicit arrival time on leg {leg.leg_id}."
                    )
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
            return FeasibilityStatus.UNSUPPORTED, (
                "Cargo allocation quantity/basis does not match the request.",
            )
        if (
            allocation.loss_quantity_tonnes > 1e-7
            or not math.isclose(
                allocation.delivered_quantity_tonnes,
                request.cargo.quantity_tonnes,
                rel_tol=1e-10,
                abs_tol=1e-7,
            )
        ):
            status = FeasibilityStatus.INFEASIBLE
            reasons.append("Candidate does not deliver the complete requested cargo quantity.")
        if plan.mode is HandlingMode.LIGHTERAGE:
            decision = plan.lighterage_decision
            if decision is None:
                return FeasibilityStatus.INSUFFICIENT_DATA, ("Lighterage evaluation is missing.",)
            if decision.feasibility_status is not FeasibilityStatus.FEASIBLE:
                status = decision.feasibility_status
                reasons.extend(decision.rejection_reasons)
            if decision.loss_quantity_wmt > 1e-7 or not math.isclose(
                decision.delivered_quantity_wmt,
                decision.loaded_quantity_wmt,
                rel_tol=1e-10,
                abs_tol=1e-6,
            ):
                status = FeasibilityStatus.INFEASIBLE
                reasons.append("Lighterage does not deliver all cargo after explicit losses.")
        if plan.mode is HandlingMode.TRANSSHIPMENT:
            decision = plan.transshipment_decision
            if decision is None:
                return FeasibilityStatus.INSUFFICIENT_DATA, ("Transshipment evaluation is missing.",)
            if decision.feasibility_status is not FeasibilityStatus.FEASIBLE:
                status = decision.feasibility_status
                reasons.extend(decision.rejection_reasons)
            if decision.loss_quantity_tonnes > 1e-7:
                status = FeasibilityStatus.INFEASIBLE
                reasons.append("Transshipment does not deliver all cargo after explicit losses.")
            if set(decision.leg_ids) != {leg.leg_id for leg in plan.legs}:
                return FeasibilityStatus.UNSUPPORTED, (
                    "Transshipment leg evidence does not match the candidate plan legs.",
                )
        if plan.cost_error:
            status = FeasibilityStatus.INSUFFICIENT_DATA
            reasons.append(plan.cost_error)
        if plan.cost_breakdown is None:
            status = FeasibilityStatus.INSUFFICIENT_DATA
            reasons.append("Complete candidate cost breakdown is missing.")
        else:
            cost = plan.cost_breakdown
            if cost.currency != request.currency:
                return FeasibilityStatus.UNSUPPORTED, ("Candidate cost currency does not match request.",)
            expected = sum(line.amount for line in cost.lines)
            if not math.isfinite(expected) or not math.isclose(
                expected, cost.total_amount, rel_tol=1e-10, abs_tol=1e-7
            ):
                return FeasibilityStatus.UNSUPPORTED, ("Cost breakdown total is inconsistent.",)
            if any(line.currency != request.currency for line in cost.lines):
                return FeasibilityStatus.UNSUPPORTED, ("A cost line uses a different currency.",)
        sources_valid, _, source_error = _transportation_sources_valid(plan, request)
        if not sources_valid:
            status = FeasibilityStatus.UNSUPPORTED
            reasons.append(source_error or "Candidate source validation failed.")
        return status, tuple(dict.fromkeys(reasons))


def _transportation_rejected_status(
        rejected: Sequence[tuple[MultiLegTransportationPlan, FeasibilityStatus]],
) -> SolverStatus:
        statuses = {status for _, status in rejected}
        if statuses == {FeasibilityStatus.INFEASIBLE}:
            return SolverStatus.INFEASIBLE
        if FeasibilityStatus.UNSUPPORTED in statuses:
            return SolverStatus.UNSUPPORTED
        return SolverStatus.INSUFFICIENT_DATA


def solve_transportation_candidates(
        request: TransportationOptimizationInput,
        *,
        relative_tolerance: float = 1e-9,
        absolute_tolerance: float = 1e-7,
) -> TransportationOptimizationResult:
        """Choose one complete direct, lighterage, or transshipment plan by total cost."""
        if (
            not math.isfinite(relative_tolerance)
            or relative_tolerance < 0
            or not math.isfinite(absolute_tolerance)
            or absolute_tolerance < 0
        ):
            raise ValueError("Solver tolerances must be finite and nonnegative.")
        plans = request.candidate_plans
        ids = [plan.candidate_id for plan in plans]
        if len(ids) != len(set(ids)):
            return TransportationOptimizationResult(
                status=SolverStatus.INVALID_INPUT,
                solver_name="SCIP",
                solver_version=None,
                objective_value=None,
                currency=request.currency,
                solve_duration_seconds=0.0,
                candidate_count=len(plans),
                feasible_candidate_ids=(),
                rejected_candidates=plans,
                selected_plan=None,
                equivalent_optimal_candidate_ids=(),
                runner_up_candidate_id=None,
                runner_up_cost=None,
                variable_count=0,
                constraint_count=0,
                diagnostics={"reason": "Candidate IDs must be unique."},
            )
        if not plans:
            return TransportationOptimizationResult(
                status=SolverStatus.INVALID_INPUT,
                solver_name="SCIP",
                solver_version=None,
                objective_value=None,
                currency=request.currency,
                solve_duration_seconds=0.0,
                candidate_count=0,
                feasible_candidate_ids=(),
                rejected_candidates=(),
                selected_plan=None,
                equivalent_optimal_candidate_ids=(),
                runner_up_candidate_id=None,
                runner_up_cost=None,
                variable_count=0,
                constraint_count=0,
                diagnostics={"reason": "No complete candidate plans were supplied."},
            )

        eligible: list[MultiLegTransportationPlan] = []
        rejected: list[MultiLegTransportationPlan] = []
        rejection_detail: dict[str, tuple[str, ...]] = {}
        statuses: list[tuple[MultiLegTransportationPlan, FeasibilityStatus]] = []
        for plan in plans:
            status, reasons = _transportation_plan_reasons(plan, request)
            if status is None:
                eligible.append(plan)
            else:
                rejected.append(plan)
                rejection_detail[plan.candidate_id] = reasons
                statuses.append((plan, status))
        if not eligible:
            return TransportationOptimizationResult(
                status=_transportation_rejected_status(statuses),
                solver_name="SCIP",
                solver_version=None,
                objective_value=None,
                currency=request.currency,
                solve_duration_seconds=0.0,
                candidate_count=len(plans),
                feasible_candidate_ids=(),
                rejected_candidates=tuple(rejected),
                selected_plan=None,
                equivalent_optimal_candidate_ids=(),
                runner_up_candidate_id=None,
                runner_up_cost=None,
                variable_count=0,
                constraint_count=0,
                diagnostics={
                    "reason": "No candidate has feasible delivery, eligible provenance, and complete costs.",
                    "candidate_rejection_reasons": rejection_detail,
                },
            )
        try:
            solver = create_scip_solver()
        except ScipUnavailableError as error:
            return TransportationOptimizationResult(
                status=SolverStatus.SOLVER_UNAVAILABLE,
                solver_name="SCIP",
                solver_version=None,
                objective_value=None,
                currency=request.currency,
                solve_duration_seconds=0.0,
                candidate_count=len(plans),
                feasible_candidate_ids=tuple(plan.candidate_id for plan in eligible),
                rejected_candidates=tuple(rejected),
                selected_plan=None,
                equivalent_optimal_candidate_ids=(),
                runner_up_candidate_id=None,
                runner_up_cost=None,
                variable_count=0,
                constraint_count=0,
                diagnostics={"reason": str(error), "candidate_rejection_reasons": rejection_detail},
            )
        variables = [solver.BoolVar(f"transport_plan_{i}") for i in range(len(eligible))]
        exactly_one = solver.Constraint(1, 1, "select_exactly_one_complete_plan")
        objective = solver.Objective()
        for variable, plan in zip(variables, eligible, strict=True):
            exactly_one.SetCoefficient(variable, 1)
            objective.SetCoefficient(variable, plan.total_cost)
        objective.SetMinimization()
        started = monotonic()
        raw_status = solver.Solve()
        duration = monotonic() - started
        status = _solver_status(raw_status, solver)
        version = solver.SolverVersion()
        selected: MultiLegTransportationPlan | None = None
        value: float | None = None
        equivalent_ids: tuple[str, ...] = ()
        runner_up: MultiLegTransportationPlan | None = None
        if status in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE}:
            chosen = [
                plan
                for variable, plan in zip(variables, eligible, strict=True)
                if variable.solution_value() > 0.5
            ]
            if not chosen:
                status = SolverStatus.NOT_SOLVED
            else:
                value = chosen[0].total_cost
                if status is SolverStatus.OPTIMAL:
                    equivalent_ids = tuple(
                        sorted(
                            plan.candidate_id
                            for plan in eligible
                            if math.isclose(
                                plan.total_cost,
                                value,
                                rel_tol=relative_tolerance,
                                abs_tol=absolute_tolerance,
                            )
                        )
                    )
                    selected = next(
                        plan for plan in eligible if plan.candidate_id == equivalent_ids[0]
                    )
                    value = selected.total_cost
                else:
                    selected = chosen[0]
                ranked = sorted(
                    (plan for plan in eligible if plan.candidate_id != selected.candidate_id),
                    key=lambda plan: (plan.total_cost, plan.candidate_id),
                )
                runner_up = ranked[0] if ranked else None
        return TransportationOptimizationResult(
            status=status,
            solver_name="SCIP",
            solver_version=version,
            objective_value=value,
            currency=request.currency,
            solve_duration_seconds=duration,
            candidate_count=len(plans),
            feasible_candidate_ids=tuple(plan.candidate_id for plan in eligible),
            rejected_candidates=tuple(rejected),
            selected_plan=selected,
            equivalent_optimal_candidate_ids=equivalent_ids,
            runner_up_candidate_id=runner_up.candidate_id if runner_up else None,
            runner_up_cost=runner_up.total_cost if runner_up else None,
            variable_count=len(variables),
            constraint_count=1,
            diagnostics={
                "raw_solver_status": raw_status,
                "candidate_rejection_reasons": rejection_detail,
                "tie_break": "lexicographically smallest candidate_id among equivalent optima",
                "exactly_one_constraint": "sum(complete plan binaries) = 1",
            },
        )
