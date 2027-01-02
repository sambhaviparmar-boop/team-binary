from dataclasses import replace
from datetime import datetime, timedelta
from math import isclose
from uuid import uuid4

from backend.app.services.vessel_baselines import haldia_baselines
from sprint3.optimization.cargo_request.schemas import (
    CargoAllocation, ConfigurationError, DataClassification, FeasibilityStatus, HandlingMode,
    MultiLegTransportationPlan, SolverStatus, ValidationMode, WeightBasis,
)
from sprint3.optimization.final_recommendation.api_contract import build_recommendation_response
from sprint3.optimization.independent_verification.oracle import verify_transportation_result
from sprint3.optimization.optimization.solver import ScipUnavailableError, solve_transportation_candidates
from sprint3.optimization.physical_feasibility.vessel_intake import convert_quantity_basis
from sprint3.optimization.transportation_alternatives.transfer_optimizer import (
    TransshipmentRequest, evaluate_lighterage, evaluate_transshipment,
)
from sprint3.tests import transfer_fixtures as fixture

# Existing independent verification fixture handoff, scoped to the authored December 2026 example.
HALDIA_FIXTURE_HANDOFF = datetime(2026, 12, 3, 18, tzinfo=fixture.TZ)

EXAMPLES = [
    {"id": "haldia-lighterage", "label": "Haldia direct, tide and lighterage",
     "quantity_wmt": 10000, "editable_quantity": True,
     "vessel_ids": ["synthetic-handymax", "synthetic-panamax"],
     "route": "Paradip → Haldia, December 5 Haldia tide and delivery window"},
    {"id": "dhamra-transshipment", "label": "Dhamra transshipment to Haldia",
     "quantity_wmt": 10000, "editable_quantity": False,
     "vessel_ids": ["synthetic-handymax", "synthetic-supramax"],
     "route": "Paradip → Dhamra → Haldia, December 10 Haldia delivery window"},
]


def cost_lines(breakdown):
    return [
        {
            "cost_code": line.cost_code,
            "scope_id": line.scope_id,
            "quantity": line.quantity,
            "quantity_unit": line.quantity_unit,
            "unit_rate": line.unit_rate,
            "rate_unit": line.rate_unit,
            "amount": line.amount,
            "currency": line.currency,
        }
        for line in breakdown.lines
    ] if breakdown else []


def tide_evidence(wait, vessel):
    window = wait.tide_slot.window
    feasible = wait.feasibility_status is FeasibilityStatus.FEASIBLE
    return {
        "vessel": vessel,
        "window_id": window.window_id,
        "window_start": window.starts_at.isoformat(),
        "window_end": window.ends_at.isoformat(),
        "arrival_at": wait.estimated_arrival_at.isoformat(),
        "deadline": wait.delivery_deadline.isoformat(),
        "draft_limit_m": window.allowable_draft_m,
        "entry_at": wait.entry_at.isoformat() if feasible and wait.entry_at else None,
        "waiting_hours": wait.waiting_hours if feasible else None,
        "status": wait.feasibility_status.value,
        "reasons": list(wait.rejection_reasons),
        "cost_breakdown": cost_lines(wait.cost_breakdown) if feasible else [],
    }


def rejected_candidate(candidate_id, method, vessel, status, reasons, **details):
    reasons = list(reasons)
    kind = details.pop("rejection_type", None)
    if kind is None:
        message = " ".join(reasons).lower()
        if "transfer capacity is insufficient" in message:
            kind, status = "transfer_capacity", FeasibilityStatus.INFEASIBLE
        elif "service is explicitly unavailable" in message:
            kind, status = "service_unavailable", FeasibilityStatus.INFEASIBLE
        elif status is FeasibilityStatus.INSUFFICIENT_DATA:
            kind = "missing_data"
        elif status is FeasibilityStatus.INFEASIBLE:
            if any(term in message for term in ("deadline", "departs before", "window has closed",
                                                "outside the supplied arrival window", "does not fit inside")):
                kind = "schedule"
            else:
                kind = "physical"
        else:
            kind = "unavailable"
    return {
        "candidate_id": candidate_id, "transportation_mode": method, "vessel": vessel,
        "rejection_classification": status.value, "rejection_type": kind, "reasons": reasons, **details,
    }


def lighterage_handoff(decision, legs):
    completion = HALDIA_FIXTURE_HANDOFF + timedelta(hours=decision.transfer_duration_hours)
    departure = min(leg.departure_at for leg in legs)
    return completion, departure


def haldia_candidates(cargo, vessel_ids):
    slot = fixture.tide_slot()
    plans, rejected, methods = [], [], {}
    for vessel_class, candidate_id, method in (
        ("Handymax", "synthetic-direct-handymax", "direct"),
        ("Panamax", "synthetic-panamax-tide", "tide-dependent direct"),
    ):
        vessel = fixture.vessel(vessel_class)
        if vessel.vessel_id not in vessel_ids:
            continue
        wait = fixture.waiting_decision(vessel, cargo, selected_slot=slot)
        methods[candidate_id] = method
        if wait.feasibility_status is FeasibilityStatus.FEASIBLE and wait.cost_breakdown:
            plans.append(fixture.direct_plan(
                cargo, candidate_id=candidate_id, selected_vessel=vessel, selected_slot=slot,
            ))
        else:
            status = wait.feasibility_status
            if status is FeasibilityStatus.FEASIBLE:
                status = FeasibilityStatus.INSUFFICIENT_DATA
            rejected.append(rejected_candidate(
                candidate_id, method, vessel_class, status,
                (*wait.rejection_reasons, *((wait.cost_error,) if wait.cost_error else ())),
                tide_checks=[tide_evidence(wait, vessel_class)],
            ))

    candidate_id = "synthetic-panamax-lighterage"
    if not {"synthetic-handymax", "synthetic-panamax"}.issubset(vessel_ids):
        rejected.append(rejected_candidate(
            candidate_id, "lighterage", "Panamax and Handymax", FeasibilityStatus.UNSUPPORTED,
            ["This lighterage service requires both its mother and lighter vessel candidates."],
        ))
        return plans, rejected, methods, None
    request = fixture.make_lighterage_request(cargo_quantity=cargo.quantity_tonnes)
    # Retain the authored slot and schedule, and give each wait the current cargo context.
    waits = tuple(
        fixture.waiting_decision(
            leg.vessel, replace(cargo, quantity_tonnes=leg.cargo_quantity_tonnes), selected_slot=slot,
        )
        for leg in (request.mother_leg, request.lightered_cargo_leg)
        if any(wait.vessel_id == leg.vessel.vessel_id for wait in request.waiting_decisions)
    )
    request = replace(request, cargo=cargo, waiting_decisions=waits)
    evaluation = evaluate_lighterage(request)
    if evaluation.status is FeasibilityStatus.FEASIBLE and evaluation.cost_breakdown:
        decision = evaluation.decision
        completion, departure = lighterage_handoff(decision, evaluation.legs)
        if completion > departure:
            rejected.append(rejected_candidate(
                candidate_id, "lighterage", "Panamax and Handymax", FeasibilityStatus.INFEASIBLE,
                [f"Synthetic lighterage completion {completion.isoformat()} is after the applicable departure {departure.isoformat()}."],
                rejection_type="schedule",
            ))
            return plans, rejected, methods, request
        plans.append(MultiLegTransportationPlan(
            candidate_id=candidate_id,
            mode=HandlingMode.LIGHTERAGE, cargo=cargo, legs=evaluation.legs,
            allocation=CargoAllocation(
                cargo.request_id, cargo.weight_basis, cargo.quantity_tonnes,
                decision.retained_quantity_wmt, decision.lightered_quantity_wmt,
                decision.delivered_quantity_wmt, decision.loss_quantity_wmt,
            ),
            cost_breakdown=evaluation.cost_breakdown, feasibility_status=evaluation.status,
            rejection_reasons=evaluation.reasons, cost_error=evaluation.cost_error,
            classification=DataClassification.SYNTHETIC, transfer_service=request.service,
            waiting_decisions=request.waiting_decisions, lighterage_decision=decision,
        ))
    else:
        rejected.append(rejected_candidate(
            candidate_id, "lighterage", request.mother_leg.vessel.vessel_class,
            evaluation.status if evaluation.status is not FeasibilityStatus.FEASIBLE else FeasibilityStatus.INSUFFICIENT_DATA,
            (*evaluation.reasons, *((evaluation.cost_error,) if evaluation.cost_error else ())),
        ))
    return plans, rejected, methods, request


def delivery_date(plan):
    if plan.waiting_decisions and all(wait.delivery_at for wait in plan.waiting_decisions):
        return max(wait.delivery_at.date() for wait in plan.waiting_decisions)
    return None


def plan_details(plan, method, delivery_deadline):
    first, last = plan.legs[0], plan.legs[-1]
    details = {
        "candidate_id": plan.candidate_id,
        "transportation_mode": method,
        "vessel": first.vessel.vessel_class,
        "port": last.destination.port_name,
        "berth": last.destination.berth.berth_id if last.destination.berth else None,
        "objective_cost": plan.total_cost,
        "cost_breakdown": cost_lines(plan.cost_breakdown),
        "legs": [{
            "id": leg.leg_id,
            "vessel": leg.vessel.vessel_class,
            "origin": leg.origin.port_name,
            "destination": leg.destination.port_name,
            "quantity": leg.cargo_quantity_tonnes,
            "basis": leg.weight_basis.value,
            "departure_at": leg.departure_at.isoformat(),
            "arrival_at": leg.arrival_at.isoformat(),
        } for leg in plan.legs],
        "tide_checks": [
            tide_evidence(wait, next(leg.vessel.vessel_class for leg in plan.legs
                                     if leg.vessel.vessel_id == wait.vessel_id))
            for wait in plan.waiting_decisions
        ],
    }
    completion = delivery_date(plan)
    if completion:
        details["schedule"] = {
            "latest_delivery_date": completion.isoformat(),
            "delivery_deadline": delivery_deadline.isoformat() if delivery_deadline else None,
            "status": FeasibilityStatus.FEASIBLE.value,
        }
    if plan.lighterage_decision:
        decision = plan.lighterage_decision
        completion, departure = lighterage_handoff(decision, plan.legs)
        details["transfer"] = {
            "service_id": decision.service_id,
            "mother_vessel": first.vessel.vessel_class,
            "connecting_vessel": last.vessel.vessel_class,
            "quantity": decision.lightered_quantity_wmt,
            "retained_wmt": decision.retained_quantity_wmt,
            "transfer_start_at": HALDIA_FIXTURE_HANDOFF.isoformat(),
            "transfer_complete_at": completion.isoformat(),
            "connecting_departure_at": departure.isoformat(),
            "basis": "WMT",
            "hours": decision.transfer_duration_hours,
            "post_transfer_draft_m": decision.post_lighterage_draft_m,
            "service_capacity_wmt": plan.transfer_service.capacity_tonnes,
            "throughput_wmt_per_day": plan.transfer_service.throughput_tonnes_per_day,
        }
    if plan.transshipment_decision:
        decision = plan.transshipment_decision
        details["transfer"] = {
            "service_id": decision.service_id,
            "mother_vessel": first.vessel.vessel_class,
            "connecting_vessel": last.vessel.vessel_class,
            "intermediate_port": first.destination.port_name,
            "final_destination": last.destination.port_name,
            "quantity": plan.allocation.transferred_quantity_tonnes,
            "basis": decision.weight_basis.value,
            "hours": decision.transfer_duration_hours,
            "storage_hours": decision.storage_duration_hours,
            "transfer_start_at": (first.arrival_at + timedelta(hours=first.unloading_duration_hours)).isoformat(),
            "transfer_complete_at": (first.arrival_at + timedelta(
                hours=first.unloading_duration_hours + decision.transfer_duration_hours,
            )).isoformat(),
            "connecting_departure_at": last.departure_at.isoformat(),
            "service_capacity_wmt": plan.transfer_service.capacity_tonnes,
            "throughput_wmt_per_day": plan.transfer_service.throughput_tonnes_per_day,
        }
    return details


def fixed_dhamra_candidate(cargo, vessel_ids):
    candidate_id = "synthetic-dhamra-transshipment"
    if not {"synthetic-handymax", "synthetic-supramax"}.issubset(vessel_ids):
        return [], [rejected_candidate(
            candidate_id, "transshipment", "Handymax and Supramax", FeasibilityStatus.UNSUPPORTED,
            ["The existing onward service requires both Handymax and Supramax."],
        )], {}
    if not isclose(cargo.quantity_tonnes, fixture.cargo().quantity_tonnes, rel_tol=0, abs_tol=1e-7):
        return [], [rejected_candidate(
            candidate_id, "transshipment", "Handymax and Supramax", FeasibilityStatus.INSUFFICIENT_DATA,
            ["The verified synthetic connecting timetable covers 10,000 WMT. A different wet quantity needs a compatible onward schedule."],
        )], {}

    plan = fixture.transshipment_plan(candidate_id=candidate_id)
    # Replace only the pricing cargo context. The equivalent wet parcel keeps the existing schedule.
    cargo = replace(cargo, quantity_tonnes=plan.cargo.quantity_tonnes)
    existing_wait = plan.waiting_decisions[0]
    wait = fixture.waiting_decision(
        plan.legs[-1].vessel, cargo, selected_slot=existing_wait.tide_slot,
        estimated_arrival_at=existing_wait.estimated_arrival_at,
        delivery_deadline=existing_wait.delivery_deadline,
    )
    evaluation = evaluate_transshipment(TransshipmentRequest(
        cargo=cargo, service=plan.transfer_service, legs=plan.legs,
        intermediate_port_id=plan.transshipment_decision.intermediate_port_id,
        evaluation_date=fixture.EVALUATION_DATE, validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD", storage_duration_hours=plan.transshipment_decision.storage_duration_hours,
        waiting_decisions=(wait,),
    ))
    if evaluation.status is not FeasibilityStatus.FEASIBLE or evaluation.cost_breakdown is None:
        return [], [rejected_candidate(
            candidate_id, "transshipment", "Handymax and Supramax",
            evaluation.status if evaluation.status is not FeasibilityStatus.FEASIBLE else FeasibilityStatus.INSUFFICIENT_DATA,
            (*evaluation.reasons, *((evaluation.cost_error,) if evaluation.cost_error else ())),
        )], {}
    return [replace(
        plan, cargo=cargo, allocation=replace(plan.allocation, request_id=cargo.request_id),
        legs=evaluation.legs, cost_breakdown=evaluation.cost_breakdown, waiting_decisions=(wait,),
        transshipment_decision=evaluation.decision,
    )], [], {}


def shipment_scope(plan):
    first, last = plan.legs[0], plan.legs[-1]
    return (
        plan.cargo, first.origin.port_id, last.destination.port_id,
        last.destination.berth.berth_id if last.destination.berth else None,
        first.departure_at, frozenset(wait.delivery_deadline for wait in plan.waiting_decisions),
        plan.cost_breakdown.currency if plan.cost_breakdown else None,
    )


def transportation_response(request_id, example, original_cargo, vessel_ids, *, delivery_deadline=None):
    haldia = example == "haldia-lighterage"
    cargo = replace(original_cargo, quantity_tonnes=convert_quantity_basis(
        original_cargo.quantity_tonnes, from_basis=original_cargo.weight_basis,
        to_basis=WeightBasis.WMT, moisture_percent=original_cargo.moisture_percent,
    ), weight_basis=WeightBasis.WMT)
    explanation = {
        "solver_status": SolverStatus.INSUFFICIENT_DATA.value,
        "selected_plan": None, "expected_cost": None, "cost_breakdown": [],
        "constraint_explanations": [], "binding_constraints": [], "alternatives": [],
        "runner_up": None, "rejected_candidates": [],
        "assumptions": [
            "Synthetic Sprint 3 coking-coal shipment context assessed 2026-12-05. Cargo pricing uses the submitted moisture.",
            "Each case uses its existing authored schedules, transfer service and USD charge inputs.",
        ],
        "warnings": [
            "Synthetic development example only. No operational availability or tariff is certified.",
            "Dhamra's later Haldia schedule is evaluated separately from the direct and lighterage case.",
        ],
    }
    lighterage_request = None
    try:
        if haldia:
            plans, rejected, methods, lighterage_request = haldia_candidates(cargo, vessel_ids)
        else:
            plans, rejected, methods = fixed_dhamra_candidate(cargo, vessel_ids)
    except (ConfigurationError, OSError):
        plans, rejected, methods = [], [], {}
        explanation["warnings"].append("The synthetic vessel, port, tide or transfer inputs could not be loaded.")
    explanation["rejected_candidates"] = rejected

    oracle = None
    baselines = None
    if plans and any(shipment_scope(plan) != shipment_scope(plans[0]) for plan in plans):
        plans = []
        explanation["warnings"].append(
            "Candidate comparison unavailable: cargo, route, berth, schedule or currency scopes differ."
        )
        rejected.clear()
    deadline_rejected_all = False
    if delivery_deadline and plans:
        eligible = []
        timing_missing = False
        for plan in plans:
            completion = delivery_date(plan)
            method = methods.get(plan.candidate_id, plan.mode.value)
            if completion is None:
                reason = "The authored schedule has no verified final delivery time for this option."
                status = FeasibilityStatus.INSUFFICIENT_DATA
            elif completion > delivery_deadline:
                reason = f"Authored delivery is on {completion}, after the submitted deadline {delivery_deadline}."
                status = FeasibilityStatus.INFEASIBLE
            else:
                eligible.append(plan)
                continue
            timing_missing |= status is FeasibilityStatus.INSUFFICIENT_DATA
            rejected.append(rejected_candidate(
                plan.candidate_id, method, plan.legs[0].vessel.vessel_class, status, [reason],
            ))
        deadline_rejected_all = not timing_missing and not eligible
        plans = eligible
        if timing_missing and eligible:
            explanation["warnings"].append("Incomplete comparison. An option lacked a verified final delivery time.")
        explanation["warnings"].append(
            "The delivery deadline checks the existing timetable. Vessel and transfer times remain fixed."
        )
    if plans:
        request = fixture.transportation_request(*plans)
        result = solve_transportation_candidates(request)
        if result.status is SolverStatus.SOLVER_UNAVAILABLE:
            raise ScipUnavailableError("SCIP is unavailable.")
        if result.status not in (
            SolverStatus.OPTIMAL, SolverStatus.INFEASIBLE, SolverStatus.INSUFFICIENT_DATA, SolverStatus.UNSUPPORTED,
        ):
            raise RuntimeError(f"Unexpected transportation solver status: {result.status.value}")
        comparison = verify_transportation_result(request, result)
        if not comparison.verified:
            raise RuntimeError(f"Independent transportation oracle disagreed: {comparison.mismatches}")
        oracle = {"verified": True, "mismatches": list(comparison.mismatches),
                  "optimal_candidate_ids": comparison.oracle_result.optimal_candidate_ids}
        feasible = {
            plan.candidate_id: plan_details(plan, methods.get(plan.candidate_id, plan.mode.value), delivery_deadline)
            for plan in plans if plan.candidate_id in result.feasible_candidate_ids
        }
        selected = feasible.get(result.selected_plan.candidate_id) if result.selected_plan else None
        if haldia:
            # All candidates passed the shared cargo, route, berth, schedule and currency check.
            lighterage = next((plan for plan in plans if plan.mode is HandlingMode.LIGHTERAGE
                              and plan.candidate_id in feasible), None)
            baselines = haldia_baselines(lighterage_request, lighterage, result.selected_plan)
        explanation.update(
            solver_status=result.status.value, selected_plan=selected,
            expected_cost=result.objective_value, cost_breakdown=selected["cost_breakdown"] if selected else [],
            alternatives=[plan for plan in feasible.values() if plan is not selected],
            runner_up=feasible.get(result.runner_up_candidate_id),
        )
        reasons = result.diagnostics.get("candidate_rejection_reasons", {})
        statuses = {item.candidate_id: item.feasibility for item in comparison.oracle_result.candidate_evaluations}
        rejected.extend(rejected_candidate(
            plan.candidate_id, methods.get(plan.candidate_id, plan.mode.value),
            plan.legs[0].vessel.vessel_class,
            statuses.get(plan.candidate_id, plan.feasibility_status),
            reasons.get(plan.candidate_id, plan.rejection_reasons),
        ) for plan in result.rejected_candidates)
    elif deadline_rejected_all or (rejected and all(item["rejection_classification"] == "INFEASIBLE" for item in rejected)):
        explanation["solver_status"] = SolverStatus.INFEASIBLE.value
    elif rejected and all(item["rejection_classification"] != "INSUFFICIENT_DATA" for item in rejected):
        explanation["solver_status"] = SolverStatus.UNSUPPORTED.value

    selected = explanation["selected_plan"]
    if selected:
        selected.update(
            cargo_quantity_tonnes=original_cargo.quantity_tonnes,
            cargo_basis=original_cargo.weight_basis.value,
            cargo_moisture_percent=original_cargo.moisture_percent,
            final_port_id="synthetic-haldia",
        )
    for method in (("transshipment",) if haldia else ("direct", "tide-dependent direct", "lighterage")):
        rejected.append(rejected_candidate(
            f"other-schedule-{method}", method, "Unavailable in this schedule",
            FeasibilityStatus.UNSUPPORTED,
            ["This method belongs to a different fixture schedule and delivery deadline."],
        ))

    response = build_recommendation_response(
        request_id=request_id, run_id=str(uuid4()), explanation=explanation,
        currency="USD", oracle_verification=oracle,
    ).to_json_compatible()
    if haldia:
        response["baseline_comparisons"] = baselines or haldia_baselines(None, None, None)
        lighterage_rejection = next((item for item in rejected if item["transportation_mode"] == "lighterage"), None)
        if lighterage_rejection and response["baseline_comparisons"][1]["baseline_cost"] is None:
            response["baseline_comparisons"][1]["reason"] = " ".join(lighterage_rejection["reasons"])
    response["data_provenance"] = [{
        "classification": "synthetic", "source_reference": fixture.SYNTHETIC_PROVENANCE.source_reference,
    }]
    return response
