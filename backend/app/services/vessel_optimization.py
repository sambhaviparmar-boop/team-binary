from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from backend.app.schemas.vessel_optimization import (
    DEFAULT_VESSEL_IDS, PORT_BERTH, VesselOptimizationRequest,
)
from backend.app.services.transportation_example import EXAMPLES, transportation_response
from backend.app.services.vessel_baselines import direct_baselines, unavailable_baselines
from backend.app.services.stochastic_vessel import (
    BOOKING_DEMO_DATE, BOOKING_FIXTURE, BOOKING_SCREEN_DATE, HALDIA_SYNTHETIC_DRAFT_M,
    forecast_scenarios, solve_joint_booking,
)
from sprint3.optimization.cargo_request.schemas import (
    CandidateCostInput,
    CargoRequest,
    ConfigurationError,
    DeterministicOptimizationInput,
    FeasibilityStatus,
    MissingRequiredDataError,
    SolverStatus,
    ValidationMode,
)
from sprint3.optimization.cost_and_uncertainty.cost_calculator import calculate_scenario_demurrage
from sprint3.optimization.final_recommendation.api_contract import build_recommendation_response
from sprint3.optimization.final_recommendation.explainer import explain_deterministic_result
from sprint3.optimization.independent_verification.oracle import verify_milp_result
from sprint3.optimization.optimization.solver import (
    ScipUnavailableError,
    direct_candidate_id,
    prepare_direct_candidate_plans,
    solve_deterministic,
)
from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.optimization.reference_data.config import load_port_constraints, load_tide_windows, load_vessel_specs
from sprint3.tests import transfer_fixtures
from sprint3.validation.deterministic_demo import _cost_schedule

FIXTURE_DIR = Path(__file__).resolve().parents[3] / "sprint3" / "tests" / "fixtures"

DIRECT_PORTS = {"synthetic-paradip", "synthetic-visakhapatnam"}
COMMODITIES = ("coking_coal", "thermal_coal")
SYNTHETIC_DIRECT_RATES = "Direct costs reuse the Sprint 3 synthetic test rate schedule."

PORT_NOTICES = {
    "synthetic-paradip": "Synthetic direct shipment and historical booking fixture available.",
    "synthetic-visakhapatnam": "Synthetic direct shipment available for coking and thermal coal.",
    "synthetic-haldia": "Dated direct pricing uses the synthetic Paradip–Haldia Handymax coking coal sailing on 4 December 2026.",
    "synthetic-dhamra": "Synthetic physical checks only. A priced transfer needs verified berth limits, a connecting service and final destination, onward schedule, capacity and freight/handling rates. Select final Haldia and the Dhamra onward context to evaluate the synthetic fixture.",
}


COMPARISON_REASON = (
    "Not directly comparable. Deterministic mode selects a vessel and berth using fixed direct costs. "
    "Stochastic mode compares vessels and booking dates for one shipment using scenario costs and a "
    "different schedule and charge scope."
)


def list_ports():
    return tuple(
        port for port in load_port_constraints(FIXTURE_DIR / "port_berth_constraints.toml")
        if port.port_id in PORT_NOTICES
    )


def get_catalog():
    try:
        scenarios = forecast_scenarios()
    except MissingRequiredDataError:
        scenarios = ()
    ports = []
    for port in list_ports():
        ports.append({
            "id": port.port_id,
            "name": port.port_name,
            "classification": port.source_tag,
            "deterministic_available": port.port_id in DIRECT_PORTS or port.port_id == "synthetic-haldia",
            "stochastic_available": port.port_id != "synthetic-dhamra",
            "destination_available": port.port_id != "synthetic-dhamra",
            "candidate_vessel_ids": (
                (*DEFAULT_VESSEL_IDS, "synthetic-handymax") if port.port_id == "synthetic-haldia" else DEFAULT_VESSEL_IDS
            ),
            "requires_tide_window": port.requires_tide_window,
            "reason": PORT_NOTICES[port.port_id],
            "berths": [{
                "id": port.berth.berth_id,
                "name": port.berth.berth_name,
                "commodities": [
                    commodity for commodity in COMMODITIES
                    if commodity in (port.berth.allowed_commodities or ())
                    and (commodity == "coking_coal" or port.port_id in DIRECT_PORTS)
                ],
            }]
            if port.berth else [],
        })
    return {
        "commodities": [
            {"id": "coking_coal", "name": "Coking coal"},
            {"id": "thermal_coal", "name": "Thermal coal"},
        ],
        "direct_rate_notice": SYNTHETIC_DIRECT_RATES,
        "forecast_scenarios": scenarios,
        "ports": ports,
        "transportation_examples": [{**example, "commodity": "coking_coal"} for example in EXAMPLES],
        "booking_fixture": {
            **BOOKING_FIXTURE, "screen_date": BOOKING_SCREEN_DATE.isoformat(),
        },
        "comparison": {"comparable": False, "reason": COMPARISON_REASON},
    }


def physical_preview(request, cargo, vessels, ports, windows):
    checks = evaluate_candidate_feasibility(
        cargo, vessels, ports, evaluation_date=request.as_of,
        validation_mode=ValidationMode.DEVELOPMENT, tide_windows=windows,
    )
    explanation = insufficient_data(PORT_NOTICES[request.planning.destination_port_id])
    if any(port.requires_tide_window for port in ports):
        if any(check.tide_window_id for check in checks):
            explanation["warnings"].append(
                "A dated synthetic tide window was checked for draft feasibility. "
                "Arrival, berth scheduling and waiting time were not evaluated."
            )
        else:
            explanation["warnings"].append("No matching tide window exists for this berth and assessment date.")

    add_physical_evidence(explanation, checks, vessels)

    sources = (port.provenance for port in ports)
    provenance = [{"classification": "synthetic", "source_reference": source.source_reference}
                  for source in dict.fromkeys(sources)]
    if any(check.tide_window_id for check in checks):
        provenance.append({
            "classification": "synthetic",
            "source_reference": "sprint3/tests/fixtures/tide_windows.toml",
        })
    return explanation, None, provenance


def add_physical_evidence(explanation, checks, vessels, *, include_rejections=True):
    vessel_classes = {vessel.vessel_id: vessel.vessel_class for vessel in vessels}
    for check in checks:
        name = vessel_classes[check.vessel_id]
        for detail in check.constraints:
            explanation["constraint_explanations"].append({
                "constraint_id": f"{check.vessel_id}:{detail.constraint_name}",
                "name": f"{name}: {detail.constraint_name}",
                "status": detail.status.value,
                "actual_value": detail.actual_value,
                "allowed_value": detail.allowed_value,
                "unit": detail.unit,
                "margin": detail.margin,
                "source_provenance": detail.data_provenance,
            })
        if include_rejections and check.status is not FeasibilityStatus.FEASIBLE:
            explanation["rejected_candidates"].append({
                "candidate_id": direct_candidate_id(check),
                "vessel": name,
                "rejection_classification": check.status.value,
                "reasons": list(check.rejection_reasons),
            })


def insufficient_data(message: str) -> dict[str, object]:
    return {
        "solver_status": SolverStatus.INSUFFICIENT_DATA.value,
        "selected_plan": None,
        "expected_cost": None,
        "cost_breakdown": [],
        "constraint_explanations": [],
        "binding_constraints": [],
        "alternatives": [],
        "runner_up": None,
        "rejected_candidates": [],
        "assumptions": ["Only supported synthetic fixture combinations are in scope."],
        "warnings": ["Synthetic development evidence only.", message],
    }


def optimize_vessel(request: VesselOptimizationRequest) -> dict[str, object]:
    cargo = CargoRequest(
        request_id=request.cargo.cargo_request_id,
        quantity_tonnes=request.cargo.quantity_tonnes,
        commodity=request.cargo.commodity,
        weight_basis=request.cargo.weight_basis,
        moisture_percent=request.cargo.moisture_percent,
    )
    try:
        if request.mode == "transportation" and request.planning.destination_port_id != "synthetic-haldia":
            raise MissingRequiredDataError((
                "a compatible priced transportation schedule for this destination. Existing authored transportation contexts "
                "have Haldia as their final destination. Direct transportation needs dated sailing, arrivals and scoped charges. "
                "Tide waiting needs compatible dated berth slots, lighterage needs capacities, handoff times and tariffs, "
                "and transshipment needs connecting sailings and complete transfer charges",
            ))
        if (request.delivery_deadline and request.mode != "stochastic"
                and not request.planning.transportation_context
                and (request.mode != "deterministic"
                     or request.planning.destination_port_id not in DIRECT_PORTS | {"synthetic-haldia"})):
            raise MissingRequiredDataError((
                "a compatible dated shipment schedule to check the delivery deadline",
            ))
        if cargo.commodity == "thermal_coal" and request.mode != "stochastic" and (
            request.planning.transportation_context or (
                request.planning.destination_port_id not in DIRECT_PORTS
            )
        ):
            raise MissingRequiredDataError((
                "dated Haldia sailing, berth/tide evidence and fixed tariffs for thermal coal. "
                "The available Haldia direct and transportation fixtures price coking coal"
                if request.planning.destination_port_id == "synthetic-haldia"
                else "a compatible dated thermal coal shipment fixture for this destination",
            ))
        if request.planning.transportation_context and request.as_of.isoformat() == "2026-12-05":
            context = request.planning.transportation_context
            fixture = next(item for item in EXAMPLES if item["id"] == context)
            if not set(request.planning.vessel_ids) <= set(fixture["vessel_ids"]):
                raise MissingRequiredDataError(("compatible vessels for the selected transportation schedule",))
            response = transportation_response(
                request.request_id, context, cargo, request.planning.vessel_ids,
                delivery_deadline=request.delivery_deadline,
            )
            response.setdefault("baseline_comparisons", unavailable_baselines(
                "Savings unavailable: no comparable B0/B1 policy prices this scheduled Haldia shipment.",
                response["expected_cost"],
            ))
            return response
        if request.planning.transportation_context:
            raise MissingRequiredDataError(("a compatible transportation schedule for this assessment date; the selected synthetic context is dated 2026-12-05",))
        explanation, oracle, provenance = solve_fixture(request, cargo)
    except MissingRequiredDataError as error:
        explanation, oracle, provenance = insufficient_data(str(error)), None, []
    except ConfigurationError:
        explanation, oracle, provenance = insufficient_data(
            "The required synthetic vessel or port/berth reference data could not be loaded."
        ), None, []

    explanation["warnings"].append(COMPARISON_REASON)
    response = build_recommendation_response(
        request_id=request.request_id,
        run_id=str(uuid4()),
        explanation=explanation,
        currency="USD",
        oracle_verification=oracle,
    ).to_json_compatible()
    if request.mode == "stochastic":
        response["baseline_comparisons"] = []
        response["booking_comparison"] = explanation.get("booking_comparison")
    else:
        response["baseline_comparisons"] = explanation.get("baseline_comparisons") or unavailable_baselines(
            "Savings unavailable: no verified comparable direct plan and B0/B1 costs for this shipment.",
            response["expected_cost"],
        )
    if provenance:
        response["data_provenance"] = provenance
    return response


def solve_fixture(request: VesselOptimizationRequest, cargo: CargoRequest):
    planning = request.planning
    all_vessels = load_vessel_specs(FIXTURE_DIR / "vessel_specs.toml")
    all_ports = list_ports()
    berth_ids = planning.berth_ids or [PORT_BERTH[planning.destination_port_id]]
    vessels = tuple(vessel for vessel in all_vessels if vessel.vessel_id in planning.vessel_ids)
    ports = tuple(
        port for port in all_ports
        if port.port_id == planning.destination_port_id
        and port.berth is not None
        and port.berth.berth_id in berth_ids
    )
    if len(vessels) != len(planning.vessel_ids) or len(ports) != len(berth_ids):
        raise MissingRequiredDataError(("requested vessel or destination berth fixtures",))

    if request.mode == "stochastic":
        port = ports[0]
        schedule = request.booking_schedule
        if (port.requires_tide_window and schedule and schedule.use_synthetic_haldia_tides
                and request.as_of == BOOKING_DEMO_DATE and cargo.commodity == "thermal_coal"):
            # Screen the synthetic vessel and berth reference against an explicit 8 m limit.
            # The modeled entry dates are checked separately. No historical tide records are substituted.
            screen_port = replace(port, max_draft_m=HALDIA_SYNTHETIC_DRAFT_M, requires_tide_window=False)
        else:
            screen_port = port
        checks = evaluate_candidate_feasibility(
            cargo, vessels, (screen_port,), evaluation_date=BOOKING_SCREEN_DATE,
            validation_mode=ValidationMode.DEVELOPMENT,
        )
        try:
            explanation, oracle, provenance = solve_joint_booking(request, cargo, vessels, port, checks)
        except MissingRequiredDataError:
            raise
        except (ValueError, OverflowError) as error:
            raise MissingRequiredDataError(("finite booking costs and dates within the supported calendar range",)) from error
        explanation["warnings"].append(
            f"Physical screening uses the separate {BOOKING_SCREEN_DATE} synthetic vessel and berth reference. "
            "It does not certify historical vessel or berth availability."
        )
        add_physical_evidence(explanation, checks, vessels, include_rejections=False)
        return explanation, oracle, provenance

    if request.mode == "deterministic" and planning.destination_port_id == "synthetic-haldia":
        if request.delivery_deadline:
            handymax = next((vessel for vessel in vessels if vessel.vessel_class == "Handymax"), None)
            if handymax is None:
                raise MissingRequiredDataError(("a priced Haldia direct sailing for the selected vessels. The dated fixture covers Handymax",))
            slot = transfer_fixtures.tide_slot()
            leg = transfer_fixtures.shipping_leg(
                "haldia-direct", handymax, transfer_fixtures.port("Paradip"), ports[0],
                cargo.quantity_tonnes, basis=cargo.weight_basis, destination_tide_slot=slot,
            )
            if request.as_of != leg.departure_at.date():
                raise MissingRequiredDataError((
                    f"a compatible dated Paradip–Haldia sailing or coastal sailing distance and matching handling/tide data. "
                    f"The priced Handymax fixture departs on {leg.departure_at.date()}. The Hay Point distance is a different lane",
                ))
            return solve_direct_fixture(request, cargo, vessels, ports, (slot.window,), authored_leg=leg)

    if planning.destination_port_id not in DIRECT_PORTS:
        windows = load_tide_windows(FIXTURE_DIR / "tide_windows.toml") if any(
            port.requires_tide_window for port in ports
        ) else ()
        return physical_preview(request, cargo, vessels, ports, windows)

    return solve_direct_fixture(request, cargo, vessels, ports)


def prepare_direct_schedule(request, cost):
    # Existing development defaults for Paradip and Visakhapatnam.
    origin = request.as_of
    handling_days = 1
    try:
        arrival = origin + timedelta(days=6)
        delivery = arrival + timedelta(days=handling_days)
    except OverflowError:
        return None, None, "missing_operational_data", ["Modeled dates do not fit within the supported calendar range."]

    demurrage_rate = next(line.amount for line in cost.charges if line.cost_code == "demurrage")
    demurrage_days, _ = calculate_scenario_demurrage(
        handling_days, 2, demurrage_rate, waiting_counts_toward_laytime=True,
    )
    evidence = {
        "voyage_start_date": origin.isoformat(), "estimated_arrival_date": arrival.isoformat(),
        "berth_entry_date": arrival.isoformat(), "estimated_delivery_date": delivery.isoformat(),
        "delivery_deadline": request.delivery_deadline.isoformat(),
        "waiting_days": 0, "demurrage_days": demurrage_days,
    }
    if delivery > request.delivery_deadline:
        return None, evidence, "schedule", [
            f"Modeled delivery on {delivery} exceeds the {request.delivery_deadline} delivery deadline.",
        ]
    return replace(cost, waiting_days=0, demurrage_days=demurrage_days), evidence, None, []


def prepare_authored_direct_schedule(request, cargo, leg):
    wait = transfer_fixtures.waiting_decision(
        leg.vessel, cargo, selected_slot=leg.destination_tide_slot, estimated_arrival_at=leg.arrival_at,
    )
    if wait.feasibility_status is not FeasibilityStatus.FEASIBLE or wait.cost_breakdown is None:
        kind = "schedule" if wait.feasibility_status is FeasibilityStatus.INFEASIBLE else "missing_operational_data"
        return None, None, kind, list(wait.rejection_reasons) + ([wait.cost_error] if wait.cost_error else [])
    if wait.waiting_rate is None or wait.demurrage_rate is None:
        return None, None, "missing_pricing", ["The dated Haldia waiting or demurrage rate is missing."]
    quantities = {line.cost_code: line.quantity for line in wait.cost_breakdown.lines}
    evidence = {
        "voyage_start_date": leg.departure_at.date().isoformat(),
        "estimated_arrival_date": leg.arrival_at.date().isoformat(),
        "voyage_hours": (leg.arrival_at - leg.departure_at).total_seconds() / 3600,
        "berth_entry_date": wait.entry_at.date().isoformat(),
        "estimated_delivery_date": wait.delivery_at.date().isoformat(),
        "delivery_deadline": request.delivery_deadline.isoformat(),
        "waiting_days": quantities.get("waiting", 0),
        "demurrage_days": quantities.get("demurrage", 0),
    }
    if wait.delivery_at.date() > request.delivery_deadline:
        return None, evidence, "schedule", [
            f"Authored delivery on {wait.delivery_at.date()} exceeds the {request.delivery_deadline} delivery deadline.",
        ]
    cost = CandidateCostInput(
        charges=leg.cost_parameters + (wait.waiting_rate, wait.demurrage_rate),
        waiting_days=evidence["waiting_days"], demurrage_days=evidence["demurrage_days"], additional_quantities={},
    )
    return cost, evidence, None, []


def solve_direct_fixture(request, cargo, vessels, ports, windows=(), *, authored_leg=None):
    scope = {
        "evaluation_date": authored_leg.arrival_at.date() if authored_leg else request.as_of,
        "validation_mode": ValidationMode.DEVELOPMENT,
    }
    feasibility = evaluate_candidate_feasibility(cargo, vessels, ports, tide_windows=windows, **scope)
    vessels_by_id = {vessel.vessel_id: vessel for vessel in vessels}
    scheduled = request.delivery_deadline is not None
    haldia = ports[0].port_id == "synthetic-haldia"
    costs, missing_rates, schedules, excluded = {}, {}, {}, []
    for check in feasibility:
        candidate_id = direct_candidate_id(check)
        vessel = vessels_by_id[check.vessel_id]
        kind, reasons = None, []
        if check.status is not FeasibilityStatus.FEASIBLE:
            kind = "physical" if check.status is FeasibilityStatus.INFEASIBLE else "missing_operational_data"
            reasons = list(check.rejection_reasons)
        else:
            cost = None
            if authored_leg is not None and vessel.vessel_id == authored_leg.vessel.vessel_id:
                cost, evidence, kind, reasons = prepare_authored_direct_schedule(request, cargo, authored_leg)
                if evidence:
                    schedules[candidate_id] = evidence
            elif not haldia and check.vessel_id in DEFAULT_VESSEL_IDS:
                cost = _cost_schedule(vessel.vessel_class)
                if scheduled:
                    cost, evidence, kind, reasons = prepare_direct_schedule(request, cost)
                    if evidence:
                        schedules[candidate_id] = evidence
            else:
                message = f"No verified direct charge schedule for {vessel.vessel_class} and {cargo.commodity.replace('_', ' ')} at {ports[0].port_name}."
                missing_rates[candidate_id] = message
                kind, reasons = "missing_pricing", [message]
            if cost is not None:
                costs[candidate_id] = cost
        if scheduled and kind:
            excluded.append({
                "candidate_id": candidate_id, "vessel": vessel.vessel_class, "rejection_type": kind,
                "rejection_classification": "INFEASIBLE" if kind in ("physical", "schedule") else "INSUFFICIENT_DATA",
                "reasons": reasons or ["Required physical reference data is unavailable."],
            })

    try:
        plans = prepare_direct_candidate_plans(cargo, vessels, ports, costs, tide_windows=windows, **scope)
    except ValueError as error:
        if not scheduled:
            raise
        raise MissingRequiredDataError(("finite direct costs for the supplied operating assumptions",)) from error
    if scheduled:
        plans = tuple(plan for plan in plans if plan.candidate_id in costs)
        if not plans:
            explanation = insufficient_data("No eligible and priced direct schedule for the selected vessels.")
            if excluded and all(item["rejection_classification"] == "INFEASIBLE" for item in excluded):
                explanation["solver_status"] = SolverStatus.INFEASIBLE.value
            explanation["rejected_candidates"] = excluded
            for row in excluded:
                if row["candidate_id"] in schedules:
                    row["schedule"] = schedules[row["candidate_id"]]
            add_physical_evidence(explanation, feasibility, vessels, include_rejections=False)
            return explanation, None, []
    engine_input = DeterministicOptimizationInput(
        cargo=cargo, candidate_plans=plans, currency="USD", **scope
    )
    result = solve_deterministic(engine_input)
    if result.status is SolverStatus.SOLVER_UNAVAILABLE:
        raise ScipUnavailableError("SCIP is unavailable.")
    if result.status not in (SolverStatus.OPTIMAL, SolverStatus.INFEASIBLE, SolverStatus.INSUFFICIENT_DATA):
        raise RuntimeError(f"Unexpected solver status: {result.status.value}")

    explanation = explain_deterministic_result(engine_input, result)
    explanation["warnings"].append(SYNTHETIC_DIRECT_RATES)
    reasons = result.diagnostics.get("candidate_rejection_reasons", {})
    for candidate in explanation["rejected_candidates"]:
        candidate_id = candidate["candidate_id"]
        candidate["reasons"] = (
            [missing_rates[candidate_id]] if candidate_id in missing_rates
            else reasons.get(candidate_id, candidate["reasons"])
        )
        if candidate_id in missing_rates:
            candidate["rejection_classification"] = FeasibilityStatus.INSUFFICIENT_DATA.value
        candidate.pop("booking_offset", None)
    for alternative in explanation["alternatives"]:
        alternative.pop("booking_offset", None)
    if explanation["runner_up"]:
        explanation["runner_up"].pop("booking_offset", None)
    if result.status is SolverStatus.INSUFFICIENT_DATA or any(
        plan.cost_error or plan.physical_feasibility.status is FeasibilityStatus.INSUFFICIENT_DATA
        for plan in result.rejected_candidates
    ):
        blocked = insufficient_data("Required fixture reference or cost data is missing for the assessment date or candidates.")
        blocked["rejected_candidates"] = explanation["rejected_candidates"]
        return blocked, None, []

    comparison = verify_milp_result(engine_input, result)
    if not comparison.verified:
        raise RuntimeError(f"Independent oracle disagreed: {comparison.mismatches}")

    oracle = {
        "verified": comparison.verified,
        "objective_usd": comparison.oracle_result.objective_value,
        "optimal_candidate_ids": comparison.oracle_result.optimal_candidate_ids,
        "mismatches": comparison.mismatches,
    }
    if scheduled:
        explanation["rejected_candidates"].extend(excluded)
        if explanation["selected_plan"]:
            explanation["selected_plan"]["schedule"] = schedules[result.selected_plan.candidate_id]
            if authored_leg:
                explanation["selected_plan"]["origin_port_id"] = authored_leg.origin.port_id
        for row in (*explanation["alternatives"], *explanation["rejected_candidates"]):
            if row["candidate_id"] in schedules:
                row["schedule"] = schedules[row["candidate_id"]]
        if excluded and any(row["rejection_classification"] == "INSUFFICIENT_DATA" for row in excluded):
            explanation["warnings"].append("Incomplete comparison. The recommendation is limited to evaluated feasible direct candidates.")
        if authored_leg is None:
            explanation["warnings"].append("Direct schedules use synthetic voyage and handling durations. Vessel readiness and loading are unavailable.")
        if haldia:
            explanation["warnings"].append("The Haldia tide and fixed Handymax rates are synthetic dated fixture evidence."
                                           + (" The evaluated sailing starts at Paradip." if authored_leg else ""))
    if haldia:
        explanation["baseline_comparisons"] = unavailable_baselines(
            "No comparable B0/B1 policy for this dated Haldia direct scope.", result.objective_value,
        )
        explanation["baseline_comparisons"][0]["reason"] = "B0 is the Paradip immediate-spot policy."
    else:
        explanation["baseline_comparisons"] = direct_baselines(
            cargo, request.as_of, ports[0], vessels, result,
            rejected_by_vessel={row["vessel"]: row["reasons"] for row in excluded},
        )
    if result.selected_plan:
        sources = result.selected_plan.provenance
    else:
        sources = [item.provenance for item in (*vessels, *ports)]
    provenance = [
        {
            "classification": "synthetic",
            "source_reference": source.source_reference,
            "data_status": source.data_status.value,
            "effective_from": source.effective_from.isoformat() if source.effective_from else None,
            "effective_to": source.effective_to.isoformat() if source.effective_to else None,
        }
        for source in dict.fromkeys(sources)
    ]
    return explanation, oracle, provenance
