"""Forecast-driven research orchestration. Database and forecast modules stay read-only."""
from dataclasses import asdict, replace
from datetime import date
import multiprocessing
from queue import Empty
from threading import BoundedSemaphore
from time import perf_counter
from backend.app.database.freight_repository import FreightDataError
from backend.app.schemas.forecast import ForecastQuery
from backend.app.schemas.research import ResearchQuery
from backend.app.schemas.optimization import OptimizationRequest, OptimizationResponse
from backend.app.services.forecast import ForecastService
from backend.app.services.research import ResearchService
from backend.app.services.optimization_research import ResearchConfiguration, MANIFEST_SHA
from sprint3.optimization.cargo_request.schemas import CargoRequest, WeightBasis
from sprint3.optimization.optimization.solver import solve_deterministic
from sprint3.optimization.independent_verification.oracle import verify_milp_result

_gate = BoundedSemaphore(2)
SOLVER_SECONDS = 15

def solve_verified(request):
    result = solve_deterministic(request)
    verification = verify_milp_result(request, result)
    if not verification.verified:
        raise ValueError("Oracle disagreement")
    return {
        "status": result.status.value, "oracle_verified": True,
        "selected_candidate": asdict(result.selected_plan) if result.selected_plan else None,
        "rejected_candidates": [{"candidate_id": p.candidate_id,
            "vessel_class": p.vessel.vessel_class,
            "feasibility": asdict(p.physical_feasibility), "cost_error": p.cost_error}
            for p in result.rejected_candidates],
        "candidate_costs": [{"candidate_id": p.candidate_id,
            "cost_breakdown": asdict(p.cost_breakdown) if p.cost_breakdown else None}
            for p in result.candidate_plans],
        "solver": {"name": result.solver_name, "version": result.solver_version,
            "duration_seconds": result.solve_duration_seconds, "objective": result.objective_value,
            "objective_bound": result.objective_bound, "gap": result.optimality_gap,
            "currency": result.currency, "hard_deadline_seconds": SOLVER_SECONDS},
    }

def _worker(request, output):
    try:
        output.put(("ok", solve_verified(request)))
    except Exception:
        output.put(("error", None))

def bounded_solve(request):
    context = multiprocessing.get_context("spawn")
    output = context.Queue()
    process = context.Process(target=_worker, args=(request, output), daemon=True)
    process.start()
    try:
        try:
            status, value = output.get(timeout=SOLVER_SECONDS)
        except Empty:
            raise FreightDataError("OPTIMIZATION_TIMEOUT", "Research solver deadline exceeded.", 503) from None
        if status != "ok":
            raise FreightDataError("OPTIMIZATION_VERIFICATION_FAILED", "Solver execution or independent verification failed.", 503)
        return value
    finally:
        if process.is_alive():
            process.terminate()
        process.join()
        output.close()

class OptimizationService:
    def __init__(self, historical=None, research=None, solve=None):
        self.historical = historical or ForecastService()
        self.research = research or ResearchService()
        self.solve = solve or bounded_solve

    def optimize(self, query: OptimizationRequest):
        if not _gate.acquire(blocking=False):
            raise FreightDataError("OPTIMIZATION_BUSY", "Research optimization capacity is busy.", 503)
        try:
            return self._run(query)
        except FreightDataError:
            raise
        except (ValueError, KeyError, OSError, TypeError):
            raise FreightDataError("OPTIMIZATION_INPUT_UNAVAILABLE", "Research inputs, dates or configuration could not be validated.", 422) from None
        except Exception:
            raise FreightDataError("OPTIMIZATION_FAILED", "Research optimization is unavailable.", 503) from None
        finally:
            _gate.release()

    def _run(self, query):
        config = ResearchConfiguration()
        config.validate_date(query.forecast_origin)
        if query.source == "rolling_research":
            data = self.research.overview(ResearchQuery(
                decision_cutoff=query.planning_timestamp, origin=query.forecast_origin,
                horizon_days=query.horizon_days, route_id=query.route_id, commodity=query.commodity))
            if data.integrity != "verified":
                raise ValueError("Unverified research")
            rows = data.forecasts
            provenance = {"source": data.source, "revision": data.revision,
                "manifest_sha256": data.manifest_sha256, "decision_cutoff": data.decision_cutoff,
                "integrity": data.integrity, "stale": data.stale}
        else:
            data = self.historical.forecasts(ForecastQuery(source=query.source,
                origin=query.forecast_origin, horizon_days=query.horizon_days,
                route_id=query.route_id, commodity=query.commodity))
            rows = data.forecasts
            provenance = data.provenance.model_dump(mode="json")
        selected = []
        for vessel in query.allowed_candidates:
            matches = [r for r in rows if r.vessel_class == vessel and r.route_id == query.route_id
                       and r.commodity == query.commodity and r.horizon_days == query.horizon_days]
            if len(matches) != 1:
                raise ValueError("Missing scenario")
            row = matches[0]
            config.validate_forecast(row, query.forecast_origin)
            if hasattr(row, "available_at") and row.available_at > query.planning_timestamp:
                raise ValueError("Publication unavailable at planning time")
            selected.append(row)
        cargo = CargoRequest("dashboard1-research", query.quantity_tonnes, query.commodity,
            WeightBasis(query.weight_basis), query.moisture_percent)
        request = config.prepare(cargo, query.forecast_origin, query.allowed_candidates)
        rates = {r.vessel_class: float(r.q50) for r in selected}
        plans = []
        for plan in request.candidate_plans:
            schedule = plan.cost_input
            schedule = replace(schedule, charges=tuple(
                replace(c, amount=rates[plan.vessel.vessel_class]) if c.cost_code == "freight" else c
                for c in schedule.charges))
            plans.append(replace(plan, cost_input=schedule, cost_breakdown=None))
        # Solver revalidates physical plans and recalculates the substituted charges.
        request = replace(request, candidate_plans=tuple(plans))
        outcome = self.solve(request)
        if outcome.get("oracle_verified") is not True:
            raise FreightDataError("OPTIMIZATION_VERIFICATION_FAILED", "Independent verification did not agree.", 503)
        return OptimizationResponse(**outcome, forecast_provenance={
            **provenance, "planning_timestamp": query.planning_timestamp,
            "availability_basis": ("authenticated original publication at planning timestamp"
                if query.source == "rolling_research" else
                "on-demand historical replay; original publication availability is not asserted"),
            "forecasts": [r.model_dump(mode="json") for r in selected]},
            configuration_provenance={"version": "1", "manifest_sha256": MANIFEST_SHA,
                "original_sources": config.manifest["original_sources"],
                "freight_method": "scenario Q50 substitution", "fixture_freight_usd_dmt": 100.0},
            savings={**config.baseline_scope(), "policy": query.baseline_policy},
            warnings=["Synthetic retrospective research only; operational_ready=false.",
                "Q10/Q90 describe forecast uncertainty and are not guaranteed outcomes.",
                "Only freight is replaced. Physical constraints and non-freight fixture charges are preserved."])
