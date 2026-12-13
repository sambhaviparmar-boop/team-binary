"""Read-only reviewer adapter. Scenario assembly reuses the Sprint 3 fixtures."""

from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timezone
from decimal import Decimal
from functools import lru_cache
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from time import perf_counter
from uuid import uuid4

import psycopg
from dotenv import dotenv_values

from FreightForcasting.freight_data import _database_url
from FreightForcasting.automation.config import LOCAL_ZONE
from FreightForcasting.simulated_live.database.forecast_ledger_reader import read_forecast_publications
from FreightForcasting.simulated_live.database.connection import ResearchTarget
from FreightForcasting.simulated_live.database.forecast_projection import ForecastProjection
from FreightForcasting.simulated_live.database.forecast_sync import archive_connection
from FreightForcasting.simulated_live.forecast_contract import RESEARCH_ONLY
from FreightForcasting.simulated_live.inference import CALIBRATION_SHA, MODEL_SHA
from sprint3.optimization.cargo_request.schemas import (
    CargoAllocation, CargoRequest, DataClassification, DeterministicOptimizationInput,
    FeasibilityStatus, HandlingMode, MultiLegTransportationPlan, ValidationMode,
)
from sprint3.optimization.final_recommendation.api_contract import build_recommendation_response
from sprint3.optimization.final_recommendation.explainer import explain_deterministic_result, explain_stochastic_result
from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
from sprint3.optimization.freight_forecasting.published_forecast_adapter import PublishedForecastAdapter
from sprint3.optimization.independent_verification.oracle import (
    verify_milp_result, verify_stochastic_milp_result, verify_transportation_result,
)
from sprint3.optimization.optimization.solver import (
    create_scip_solver, direct_candidate_id, prepare_direct_candidate_plans,
    solve_deterministic, solve_transportation_candidates,
)
from sprint3.optimization.optimization.stochastic_solver import solve_stochastic
from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.optimization.supporting_modules.baseline import compare_costs, evaluate_b0, evaluate_b1
from sprint3.optimization.supporting_modules.run_repository import ValidationEvidenceRepository
from sprint3.optimization.transportation_alternatives.transfer_optimizer import evaluate_lighterage
from sprint3.tests import transfer_fixtures as transfer
from sprint3.tests.deterministic_fixtures import load_port, load_vessel
from sprint3.validation.deterministic_demo import _cost_schedule
from sprint3.validation.published_forecast_procurement_demo import replay
from sprint3.validation.stochastic_optimization_demo import build_request

ROOT = Path(__file__).resolve().parents[2]
FORECAST_DATE = date(2025, 9, 1)
FIXTURE_DATE = date(2026, 12, 5)
DIRECT_VESSELS = ("Supramax", "Panamax", "Capesize")
EVIDENCE_ID = "18cfb5a4d82de7ec5455949eefa012151654bc2d82ede724d70ac01b078a3c8b"


@dataclass(frozen=True)
class Inputs:
    mode: str
    request_id: str = "mentor-demo"
    quantity: float = 10_000
    moisture: float = 8.0
    basis: str = "WMT"
    commodity: str = "coking_coal"
    route: str = "AUS-HYD-PRD"
    port: str = "Paradip"
    vessels: tuple[str, ...] = DIRECT_VESSELS
    assessment: date = FIXTURE_DATE
    deadline: date | None = None
    horizons: tuple[int, ...] = (0, 30, 60)
    spot: float = 52.0
    congestion_days: float = 6.0
    congestion_probability: float = .10
    demurrage_rate: float = 1000.0
    laytime: float = 10.0
    draft: float = 7.8
    tariff: float = 3.0
    throughput: float = 10_000
    validation: str = "development"
    forecast_source: str = "research_csv"


PRESETS = {
    "A · Direct vessel selection": Inputs("Deterministic"),
    "B · Haldia draft & lighterage": Inputs("Transportation", request_id=transfer.cargo().request_id,
                                            moisture=10.0, port="Haldia", vessels=("Handymax", "Panamax")),
    "C · Two-leg transshipment": Inputs("Transshipment", request_id=transfer.cargo().request_id,
                                        moisture=10.0, port="Haldia", vessels=("Handymax", "Panamax")),
    "D · Stochastic booking": Inputs("Stochastic", vessels=("Panamax",), assessment=FORECAST_DATE,
                                     deadline=date(2025, 11, 20)),
    "E · No feasible vessel": Inputs("Deterministic", quantity=300_000),
    "F · Missing operational data": Inputs("Deterministic", validation="operational"),
}


@lru_cache(maxsize=2)
def forecast_adapter(source="research_csv"):
    return FrozenForecastAdapter(source=source)


@lru_cache(maxsize=8)
def references(port, vessels):
    return load_port(port), tuple(load_vessel(name) for name in vessels)


def database(url=None):
    return psycopg.connect(url or _database_url(), connect_timeout=3,
                           options="-c default_transaction_read_only=on -c statement_timeout=3000")


def system_status():
    status = {"Python": platform.python_version()}
    try:
        with database() as conn:
            conn.execute("SELECT 1").fetchone()
            extension = conn.execute("SELECT extversion FROM pg_extension WHERE extname='timescaledb'").fetchone()
        status.update(PostgreSQL="Connected · read-only", TimescaleDB=extension[0] if extension else "Not installed")
    except (psycopg.Error, RuntimeError, ValueError):
        status.update(PostgreSQL="Unavailable · local fixtures usable", TimescaleDB="Not checked")
    try:
        status["OR-Tools"] = version("ortools")
        status["SCIP"] = create_scip_solver().SolverVersion()
    except (RuntimeError, ImportError):
        status["SCIP"] = "Unavailable"
    try:
        adapter = forecast_adapter()
        verified = (adapter.model_sha256, adapter.calibration_sha256) == (MODEL_SHA, CALIBRATION_SHA)
        status["LightGBM"] = "Frozen checksums match" if verified else "Checksum mismatch"
        status["Forecast data"] = f"{len(adapter.support_matrix)} supported combinations"
    except (RuntimeError, ValueError, OSError):
        status.update(LightGBM="Frozen bundle unavailable", **{"Forecast data": "Unavailable"})
    try:
        port, vessels = references("Paradip", DIRECT_VESSELS)
        status["Reference data"] = f"{len(vessels)} vessel profiles · {port.port_name} fixture"
    except (RuntimeError, ValueError, OSError, StopIteration):
        status["Reference data"] = "Unavailable"
    return status


def historical_evidence():
    try:
        with database(os.environ.get("SPRINT3_EVIDENCE_DATABASE_URL")) as conn:
            record = ValidationEvidenceRepository(conn).retrieve(EVIDENCE_ID)
            stamp = conn.execute(
                "SELECT recorded_at FROM sprint3_evidence.validation_runs WHERE evidence_id=%s",
                (EVIDENCE_ID,),
            ).fetchone()
        if record and stamp:
            return record["result"], stamp[0].isoformat()
    except (psycopg.Error, RuntimeError, ValueError):
        pass
    return {}, None


def published_replay(vessel_class, origin=None):
    """Replay an authentic available publication using the read-only projection."""
    entries = [item for item in published_catalog("published_database") if item["eligible"]]
    if origin is not None:
        entries = [item for item in entries if item["origin"] == origin]
    if not entries:
        raise ValueError("No eligible verified research publication is available for replay.")
    selected = max(entries, key=lambda item: item["origin"])
    result = replay(PublishedForecastAdapter(research_projection()), vessel_class=vessel_class,
                    planning_as_of=selected["available_at"])
    result["publication_origin"] = selected["origin"].isoformat()
    result["publication_kind"] = selected["kind"]
    return result


def research_projection():
    """Use only the projection credential, without loading writer secrets into the dashboard."""
    settings = dotenv_values(ROOT / ".env.research-projection")
    def setting(name):
        return os.environ.get(name) or settings.get(name) or ""
    target = ResearchTarget(setting("FREIGHTIQ_FORECAST_PROJECTION_URL"),
                            setting("FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID"),
                            setting("FREIGHTIQ_CANONICAL_SYSTEM_ID"))
    return ForecastProjection(target)


def published_legacy_replay(vessel_class):
    """Attempt the original 8 December fixture without altering its planning time."""
    return replay(PublishedForecastAdapter(research_projection()), vessel_class=vessel_class)


def published_catalog(source="published_local"):
    """Discover local sealed batches or read-only database projections."""
    now = datetime.now(timezone.utc)
    if source == "published_local":
        entries = [{"origin": p.metadata["forecast_origin"], "available_at": p.metadata["available_at"],
                    "cutoff": p.rows[0]["observation_cutoff"], "kind": p.rows[0]["execution_kind"]}
                   for p in read_forecast_publications()]
    elif source == "published_database":
        projection = research_projection()
        with archive_connection(projection.target, writer=False) as connection, connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            rows = connection.execute("""
                SELECT forecast_origin, observation_cutoff, available_at, execution_kind,
                       count(*), bool_and(forecast_status = %s)
                FROM research.sprint3_forecast_projection
                GROUP BY forecast_origin, observation_cutoff, available_at, execution_kind
                ORDER BY forecast_origin
            """, (RESEARCH_ONLY,)).fetchall()
        entries = [{"origin": origin, "cutoff": cutoff, "available_at": available, "kind": kind}
                   for origin, cutoff, available, kind, count, status in rows if count == 24 and status]
    else:
        raise ValueError("Unknown published research source.")
    for item in entries:
        item["eligible"] = (item["available_at"] <= now and
                            item["available_at"].astimezone(LOCAL_ZONE).date() == item["origin"])
    return entries


class LocalPublishedProjection:
    """Expose verified ledger rows through the published adapter's projection interface."""
    def select(self, *, scenario, origin, horizon_days, planning_as_of, mode, require_raw=False):
        if mode != "research" or require_raw:
            raise ValueError("Research publications cannot serve operational or raw endpoint requests.")
        if origin != planning_as_of.astimezone(LOCAL_ZONE).date():
            raise ValueError("Publication origin differs from the planning date.")
        publications = read_forecast_publications()
        matches = [p for p in publications if p.metadata["forecast_origin"] == origin]
        if len(matches) != 1 or matches[0].metadata["available_at"] > planning_as_of:
            raise ValueError("No verified publication was available at the planning time.")
        pub = matches[0]
        rows = [r for r in pub.rows if (r["route_id"], r["vessel_class"], r["commodity"]) == scenario
                and r["horizon_days"] == horizon_days]
        if len(rows) != 1:
            raise ValueError("The verified publication does not contain the requested scenario.")
        return rows[0] | pub.metadata | {"currency": "USD", "raw_endpoints_available": False}


def local_published_pair(inputs, vessel):
    entries = [item for item in published_catalog(inputs.forecast_source) if item["origin"] == inputs.assessment]
    if len(entries) != 1 or not entries[0]["eligible"]:
        raise ValueError("The publication was not available on its forecast origin date.")
    projection = LocalPublishedProjection() if inputs.forecast_source == "published_local" else research_projection()
    return PublishedForecastAdapter(projection).select_pair(
        scenario=(inputs.route, vessel, inputs.commodity), origin=inputs.assessment,
        planning_as_of=entries[0]["available_at"], mode="research")


def forecasts(inputs, vessel):
    if inputs.forecast_source in {"published_local", "published_database"}:
        return local_published_pair(inputs, vessel)
    adapter = forecast_adapter(inputs.forecast_source)
    if (adapter.model_sha256, adapter.calibration_sha256) != (MODEL_SHA, CALIBRATION_SHA):
        raise ValueError("Frozen forecast bundle checksum does not match the expected artifacts.")
    return [
        adapter.predict_distribution(inputs.route, vessel, inputs.commodity, inputs.assessment, days)
        for days in (30, 60)
    ]


def feasibility_rows(cargo, vessels, port, assessment, validation):
    checks = evaluate_candidate_feasibility(
        cargo, vessels, (port,), evaluation_date=assessment, validation_mode=validation,
    )
    vessel_lookup = {v.vessel_id: v for v in vessels}
    rows = []
    for check in checks:
        vessel = vessel_lookup[check.vessel_id]
        draft = next((d for d in check.constraints if d.constraint_name == "vessel_loaded_draft"), None)
        berth = [f"{d.constraint_name}: {d.status.value}" for d in check.constraints
                 if "berth" in d.constraint_name or "commodity" in d.constraint_name]
        rows.append({
            "Vessel": vessel.vessel_class, "Status": check.status.value,
            "Capacity": vessel.usable_cargo_capacity_tonnes, "Requested": cargo.quantity_tonnes,
            "Basis": cargo.weight_basis.value, "DWT (t)": vessel.dwt_tonnes,
            "LOA (m)": vessel.loa_m, "Beam (m)": vessel.beam_m,
            "Loaded draft (m)": draft.actual_value if draft else None,
            "Allowable draft (m)": draft.allowed_value if draft else port.max_draft_m,
            "Berth / cargo": " · ".join(berth), "Reasons": " · ".join(check.rejection_reasons),
        })
    return checks, rows


def solver_details(result, comparison, elapsed):
    independent = getattr(comparison, "oracle_result", comparison).objective_value
    return {
        "status": result.status.value, "solver": result.solver_name,
        "version": result.solver_version, "objective": result.objective_value,
        "seconds": elapsed, "evaluated": getattr(result, "evaluated_candidates", None),
        "feasible": getattr(result, "feasible_candidates", None),
        "variables": getattr(result, "variable_count", None),
        "constraints": getattr(result, "constraint_count", None),
        "equivalent": result.equivalent_optimal_candidate_ids,
        "oracle": {"verified": comparison.verified, "mismatches": list(comparison.mismatches),
                   "objective": independent},
    }


def serialized(inputs, explanation, details):
    return build_recommendation_response(
        request_id=inputs.request_id, run_id=f"review-{uuid4()}", explanation=explanation,
        currency="USD", oracle_verification=details["oracle"],
        data_classification=RESEARCH_ONLY if inputs.forecast_source in {"published_local", "published_database"} else "synthetic",
    ).to_json()


def direct(inputs, cargo, validation, trace):
    port, vessels = references(inputs.port, inputs.vessels)
    trace[3] = "Executed · synthetic vessel and berth fixtures"
    checks, rows = feasibility_rows(cargo, vessels, port, inputs.assessment, validation)
    trace[4] = "Executed · physical constraints"
    by_id = {v.vessel_id: v for v in vessels}
    schedules = {direct_candidate_id(check): _cost_schedule(by_id[check.vessel_id].vessel_class)
                 for check in checks}
    plans = prepare_direct_candidate_plans(
        cargo, vessels, (port,), schedules, evaluation_date=inputs.assessment,
        validation_mode=validation,
    )
    trace[7] = "Executed · existing direct charge model (eligible plans)"
    request = DeterministicOptimizationInput(cargo, plans, inputs.assessment, validation, "USD")
    start = perf_counter()
    result = solve_deterministic(request)
    elapsed = perf_counter() - start
    comparison = verify_milp_result(request, result)
    trace[8] = trace[9] = "Executed"
    details = solver_details(result, comparison, elapsed)
    explanation = explain_deterministic_result(request, result)
    baseline = []
    if validation is ValidationMode.DEVELOPMENT and inputs.port == "Paradip":
        b0 = evaluate_b0(cargo, panamax=load_vessel("Panamax"), paradip=port,
                         spot_freight_rate=Decimal(str(inputs.spot)), decision_origin=inputs.assessment)
        b1 = evaluate_b1(cargo, vessels=vessels, port=port,
                         spot_freight_rate=Decimal(str(inputs.spot)), decision_origin=inputs.assessment)
        optimized = replace(b0, feasible=result.selected_plan is not None,
                            expected_cost=result.objective_value)
        for label, policy in (("B0", b0), ("B1", b1)):
            policy_cost = None
            if policy.feasible and policy.vessel_class:
                vessel = load_vessel(policy.vessel_class)
                check = evaluate_candidate_feasibility(
                    cargo, (vessel,), (port,), evaluation_date=inputs.assessment,
                    validation_mode=validation,
                )[0]
                # Use the same vessel-specific fixture rates and complete charge schedule
                # as the optimizer. The baseline policy chooses the vessel, not its price.
                schedule = _cost_schedule(policy.vessel_class)
                policy_plan = prepare_direct_candidate_plans(
                    cargo, (vessel,), (port,), {direct_candidate_id(check): schedule},
                    evaluation_date=inputs.assessment, validation_mode=validation,
                )[0]
                if policy_plan.cost_breakdown is not None:
                    policy_cost = policy_plan.cost_breakdown.total_amount
            comparable = replace(policy, feasible=policy_cost is not None, expected_cost=policy_cost)
            absolute, percentage = compare_costs(optimized, comparable)
            baseline.append({"Plan": label, "Vessel": policy.vessel_class, "Complete cost (USD)": policy_cost,
                             "Feasible": comparable.feasible, "Savings (USD)": absolute,
                             "Savings (%)": percentage, "Optimized oracle verified": comparison.verified})
        baseline.append({"Plan": "FreightIQ", "Complete cost (USD)": result.objective_value,
                         "Feasible": result.selected_plan is not None,
                         "Optimized oracle verified": comparison.verified})
    return dict(details, payload=serialized(inputs, explanation, details),
                feasibility=rows, baselines=baseline)


def stochastic(inputs, cargo, trace):
    if inputs.basis != "WMT" or inputs.vessels != ("Panamax",) or inputs.port != "Paradip":
        raise ValueError("The booking demo requires WMT and the validated Panamax–Paradip fixture.")
    if not inputs.horizons or set(inputs.horizons) - {0, 30, 60}:
        raise ValueError("Select one or more of 0, 30 and 60 days.")
    if not inputs.deadline or inputs.deadline <= inputs.assessment:
        raise ValueError("Delivery deadline must be after the assessment date.")
    if not 0 <= inputs.congestion_probability <= .8:
        raise ValueError("Severe congestion probability must be between 0 and 80%.")
    port, vessels = references(inputs.port, inputs.vessels)
    checks, rows = feasibility_rows(cargo, vessels, port, FIXTURE_DATE, ValidationMode.DEVELOPMENT)
    trace[3] = "Executed · synthetic fixture on 2026-12-05"
    trace[4] = "Executed · physical gate at fixture date"
    if not any(check.status is FeasibilityStatus.FEASIBLE for check in checks):
        return {"status": "INFEASIBLE · physical gate", "feasibility": rows}
    pair = forecasts(inputs, "Panamax")
    trace[6] = "Executed · verified 30/60-day research forecasts"
    request = build_request(
        inputs.assessment, cargo, Decimal(str(inputs.spot)), *pair,
        severe_wait=inputs.congestion_days, severe_probability=inputs.congestion_probability,
        demurrage_rate=inputs.demurrage_rate, laytime_days=inputs.laytime,
        booking_offsets=inputs.horizons, delivery_days=(inputs.deadline - inputs.assessment).days,
    )
    trace[7] = "Executed · joint scenarios and booking costs"
    start = perf_counter()
    result = solve_stochastic(request)
    elapsed = perf_counter() - start
    comparison = verify_stochastic_milp_result(request, result)
    trace[8] = trace[9] = "Executed"
    details = solver_details(result, comparison, elapsed)
    explanation = explain_stochastic_result(request, result, oracle_verification=details["oracle"])
    joint = {row.joint_scenario_id: row for row in request.joint_scenarios}
    scenarios = [
        dict(asdict(row), Booking=plan.booking_option.booking_offset_days,
             Freight=joint[row.scenario_id].freight_scenario.quantile_id,
             Congestion=joint[row.scenario_id].congestion_scenario.scenario_id)
        for plan in request.candidate_plans for row in plan.cost_breakdown.scenario_costs
    ]
    return dict(details, payload=serialized(inputs, explanation, details), feasibility=rows,
                forecasts=pair, scenarios=scenarios,
                congestion=[{"Scenario": x.scenario_id, "Days": x.wait_days, "Probability": x.probability_weight}
                            for x in request.congestion_scenarios],
                choices=[{"Candidate": p.candidate_id, "Status": p.feasibility_status.value,
                          "Complete cost (USD)": p.cost_breakdown.expected_total_cost}
                         for p in request.candidate_plans])


def transportation(inputs, trace):
    if inputs.mode == "Transshipment":
        plans = (
            transfer.direct_plan(candidate_id="synthetic-direct-handymax"),
            transfer.lighterage_plan(candidate_id="synthetic-panamax-lighterage"),
            transfer.transshipment_plan(candidate_id="synthetic-dhamra-transshipment"),
        )
        intake = plans[1].lighterage_decision
        notes = []
    else:
        service = transfer.lighterage_service(
            throughput=inputs.throughput,
            cost_parameters=(transfer.rate("lighterage", inputs.tariff, "USD/WMT"),),
        )
        request = transfer.make_lighterage_request(
            cargo_quantity=inputs.quantity, service=service, allowable_draft_m=inputs.draft,
        )
        calculated = evaluate_lighterage(request)
        intake = calculated.decision
        cargo = request.cargo
        slot = transfer.tide_slot(allowable_draft_m=inputs.draft)
        wait = transfer.waiting_decision(transfer.vessel("Panamax"), cargo, selected_slot=slot)
        plans = (transfer.direct_plan(cargo, candidate_id="synthetic-direct-handymax", selected_slot=slot),)
        notes = [{"Candidate": "Panamax · wait for selected tide", "Status": wait.feasibility_status.value,
                  "Complete cost (USD)": None, "Reasons": " · ".join(wait.rejection_reasons),
                  "Wait hours": wait.waiting_hours}]
        if wait.feasibility_status is FeasibilityStatus.FEASIBLE:
            plans += (transfer.direct_plan(cargo, candidate_id="synthetic-panamax-tide",
                                           selected_vessel=transfer.vessel("Panamax"), selected_slot=slot),)
            notes.clear()
        if calculated.cost_breakdown is not None:
            plans += (MultiLegTransportationPlan(
                candidate_id="synthetic-panamax-lighterage", mode=HandlingMode.LIGHTERAGE, cargo=cargo,
                legs=calculated.legs,
                allocation=CargoAllocation(
                    cargo.request_id, cargo.weight_basis, cargo.quantity_tonnes,
                    intake.retained_quantity_wmt, intake.lightered_quantity_wmt,
                    intake.delivered_quantity_wmt, intake.loss_quantity_wmt,
                ),
                cost_breakdown=calculated.cost_breakdown, feasibility_status=calculated.status,
                rejection_reasons=calculated.reasons, cost_error=calculated.cost_error,
                classification=DataClassification.SYNTHETIC, transfer_service=request.service,
                waiting_decisions=request.waiting_decisions, lighterage_decision=intake,
            ),)
        else:
            notes.append({"Candidate": "Panamax · lighterage", "Status": calculated.status.value,
                          "Complete cost (USD)": None,
                          "Reasons": " · ".join((*calculated.reasons, calculated.cost_error or ""))})

    trace[3] = "Executed · synthetic coastal fixtures"
    trace[4] = "Executed · leg and tide feasibility"
    trace[5] = "Executed · bounded transportation candidates"
    trace[7] = "Executed · complete transportation costs"
    request = transfer.transportation_request(*plans)
    start = perf_counter()
    result = solve_transportation_candidates(request)
    elapsed = perf_counter() - start
    comparison = verify_transportation_result(request, result)
    trace[8] = trace[9] = "Executed"
    details = solver_details(result, comparison, elapsed)
    details.update(evaluated=result.candidate_count, feasible=len(result.feasible_candidate_ids))
    selected = result.selected_plan
    choices = [{
        "Candidate": p.candidate_id, "Status": "Feasible" if p.candidate_id in result.feasible_candidate_ids else "Rejected",
        "Mode": p.mode.value, "Complete cost (USD)": p.total_cost,
        "Reasons": " · ".join(result.diagnostics.get("candidate_rejection_reasons", {}).get(p.candidate_id, p.rejection_reasons)),
    } for p in plans] + notes
    legs = [
        {"Candidate": p.candidate_id, "Leg": leg.leg_id, "Vessel": leg.vessel.vessel_class,
         "Origin": leg.origin.port_name, "Destination": leg.destination.port_name,
         "Cargo": leg.cargo_quantity_tonnes, "Basis": leg.weight_basis.value}
        for p in plans for leg in p.legs
    ]
    costs = [{"cost_code": row.cost_code, "amount": row.amount, "included_in_freight": row.included_in_freight}
             for row in selected.cost_breakdown.lines] if selected else []
    summary = {
        "solver_status": result.status.value, "expected_cost": result.objective_value,
        "selected_plan": ({"candidate_id": selected.candidate_id,
                           "vessel": selected.legs[0].vessel.vessel_class,
                           "port": selected.legs[-1].destination.port_name,
                           "transportation_mode": selected.mode.value, "booking_offset": 0}
                          if selected else None),
        "cost_breakdown": costs, "constraint_explanations": (), "binding_constraints": (),
        "alternatives": choices, "runner_up": ({"candidate_id": result.runner_up_candidate_id,
                                              "objective_cost": result.runner_up_cost}
                                             if result.runner_up_candidate_id else None),
        "rejected_candidates": [row for row in choices if row["Status"] == "Rejected"],
        "assumptions": ("Synthetic coastal fixture; not an authorized commercial route.",),
        "warnings": ("Official Dhamra S2 remains blocked.",),
    }
    allocations = [{"Candidate": p.candidate_id, "Requested": p.allocation.requested_quantity_tonnes,
                    "Retained": p.allocation.retained_quantity_tonnes, "Transferred": p.allocation.transferred_quantity_tonnes,
                    "Delivered": p.allocation.delivered_quantity_tonnes, "Loss": p.allocation.loss_quantity_tonnes}
                   for p in plans]
    return dict(details, payload=serialized(inputs, summary, details), choices=choices, legs=legs,
                intake=intake, allocations=allocations)


def run(inputs):
    """Execute a bounded scenario. No result is persisted."""
    if not inputs.vessels:
        raise ValueError("Select at least one supported vessel.")
    if inputs.deadline and inputs.deadline < inputs.assessment:
        raise ValueError("Delivery deadline cannot precede assessment.")
    validation = ValidationMode(inputs.validation)
    cargo = CargoRequest(inputs.request_id, inputs.quantity, inputs.commodity, inputs.basis, inputs.moisture)
    trace = {stage: "Not applicable" for stage in range(2, 11)}
    trace[2] = "Executed · validated typed request"
    if inputs.mode in {"Transportation", "Transshipment"}:
        result = transportation(inputs, trace)
    elif inputs.mode == "Stochastic":
        if validation is not ValidationMode.DEVELOPMENT:
            raise ValueError("Stochastic booking is available only in synthetic development mode.")
        result = stochastic(inputs, cargo, trace)
    else:
        result = direct(inputs, cargo, validation, trace)
    if result.get("payload"):
        trace[10] = "Executed · versioned Sprint 3 response"
        result["recommendation"] = json.loads(result["payload"])
    return dict(result, trace=trace, inputs=inputs)
