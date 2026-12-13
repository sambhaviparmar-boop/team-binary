"""Run one locked, incremental V2 research reconciliation."""

from datetime import date
import logging
from uuid import uuid4

from FreightForcasting.simulated_live.csv_provider import HistoricalCSVProvider
from FreightForcasting.simulated_live.forecast_contract import RESEARCH_ONLY
from FreightForcasting.simulated_live.generate_extension import output_lock
from FreightForcasting.simulated_live.inference import MODEL_VERSION, DateIndependentInference
from FreightForcasting.simulated_live.provider import DAY, canonical_json, completed_day, days_between, read_json
from .config import FROZEN_END, GENERATOR_VERSION, LOCAL_ZONE, WORKSPACE, checked_workspace, scheduled_time, utc_now
from .observations import ObservationLedger, RollingV2Provider, build_generator
from .storage import ForecastStorage, initialize_workspace, run_records, save_run


LOGGER = logging.getLogger(__name__)
FIRST_ORIGIN = FROZEN_END + DAY


def recorded_origins(records):
    return {forecast["origin"] for run in records for forecast in run["forecasts"]}


def run_daily(workspace=WORKSPACE, *, as_of=None, trigger="manual"):
    simulated = as_of is not None
    workspace = checked_workspace(workspace, simulated=simulated)
    start = utc_now()
    now = scheduled_time(as_of) if simulated else start
    cutoff = completed_day(LOCAL_ZONE.key, now)
    today = cutoff + DAY
    state = workspace / "state"
    marker = state / "workspace.json"
    if workspace.exists() and not marker.exists() and any(p.name != "state" for p in workspace.iterdir()):
        raise ValueError("Use an empty directory for a new research workspace.")
    for folder in (state, workspace / "observations", workspace / "forecasts", workspace / "manifests", workspace / "logs"):
        if folder.resolve() != folder:
            raise ValueError("Research storage directories must stay within the selected workspace.")
    state.mkdir(parents=True, exist_ok=True)
    with output_lock(state):
        initialize_workspace(workspace, simulated)
        previous = run_records(workspace)
        retry = previous[-1]["run_id"] if previous and previous[-1]["status"] in ("failed", "running") else None
        run = {
            "run_id": uuid4().hex, "status": "running", "trigger": trigger, "simulated_execution": simulated,
            "scheduled_at": scheduled_time(today).isoformat(), "started_at_utc": start.isoformat(),
            "observation_date": cutoff.isoformat(), "forecast_origin": today.isoformat(),
            "generated_observations": 0, "forecast_rows": 0, "validation_status": "pending",
            "generator_version": GENERATOR_VERSION, "model_version": MODEL_VERSION,
            "forecast_status": RESEARCH_ONLY, "retry_of": retry, "observations": [], "forecasts": [],
        }
        save_run(workspace, run)
        try:
            if cutoff < FROZEN_END:
                raise ValueError("The rolling research clock must be at or beyond the frozen V2 cutoff.")
            generator = build_generator()
            ledger = ObservationLedger(workspace)
            committed, action = ledger.ensure_current(generator, cutoff, now)
            run["observation_state"] = action
            for day in days_between(date.fromisoformat(committed["through"]) + DAY, cutoff):
                committed = ledger.append_day(committed, generator, day, now)
                run["generated_observations"] += 12
                run["observations"].append({"date": day.isoformat(), "rows": 12, "validation_status": "structural_pass"})
                save_run(workspace, run)
            run["validation_status"] = "structural_pass"

            forecasts = ForecastStorage(workspace)
            published_origins = recorded_origins(previous)
            service = provider = None
            for origin in days_between(FIRST_ORIGIN, today):
                action = forecasts.reconcile(origin)
                if action == "verified":
                    continue
                if action is None:
                    if origin.isoformat() in published_origins:
                        raise ValueError(f"Original publication manifest and forecast batch are missing for {origin}.")
                    if service is None:
                        service = DateIndependentInference()
                        provider = RollingV2Provider(HistoricalCSVProvider(), ledger, committed)
                    frame = service.forecast_provider(provider, origin=origin, cutoff=origin - DAY)
                    kind = "RETROSPECTIVE_CATCH_UP" if origin < today else (
                        "SIMULATED_DAILY" if simulated else trigger.upper())
                    forecasts.publish(origin, frame, run["run_id"], kind, simulated)
                    run["forecast_rows"] += len(frame)
                    action = "published"
                event = {"origin": origin.isoformat(), "action": action, "rows": 24,
                         "run_revisits_prior_origin": origin < today}
                if action == "published":
                    event["execution_kind"] = kind
                run["forecasts"].append(event)
                save_run(workspace, run)
            run["status"] = "success"
        except Exception as error:
            run["status"] = "failed"
            if run["validation_status"] == "pending":
                run["validation_status"] = "failed"
            run["error"] = {"type": type(error).__name__, "detail": str(error)}
            raise
        finally:
            end = utc_now()
            run["completed_at_utc"] = end.isoformat()
            run["duration_seconds"] = (end - start).total_seconds()
            save_run(workspace, run)
            LOGGER.log(logging.ERROR if run["status"] == "failed" else logging.INFO, "%s", canonical_json(run))
    return run


def pipeline_status(workspace=WORKSPACE):
    workspace = checked_workspace(workspace)
    marker = workspace / "state" / "workspace.json"
    if marker.exists():
        with output_lock(marker.parent):
            return _status(workspace, read_json(marker)["simulated"])
    return _status(workspace, False)


def _status(workspace, simulated):
    records = run_records(workspace)
    cutoff = (max(date.fromisoformat(r["observation_date"]) for r in records) if simulated and records
              else completed_day(LOCAL_ZONE.key))
    ledger = ObservationLedger(workspace)
    latest_obs = None
    observation_rows = 0
    issue = None
    try:
        state = ledger.current()
        if state is not None:
            damaged = ledger.missing_or_invalid(state)
            if damaged:
                raise ValueError(f"Missing or invalid observation artifacts: {', '.join(damaged)}.")
            latest_obs = date.fromisoformat(state["through"])
            observation_rows = state["rows"]
    except (ValueError, OSError, KeyError, TypeError) as error:
        issue = str(error)
    storage = ForecastStorage(workspace)
    published_origins = recorded_origins(records)
    completed, missing, forecast_issues = [], [], {}
    for origin in days_between(FIRST_ORIGIN, cutoff + DAY):
        try:
            is_complete = storage.complete(origin)
            if not is_complete and origin.isoformat() in published_origins:
                forecast_issues[origin.isoformat()] = "A previously published batch is incomplete. Exact recovery is required."
        except (ValueError, OSError, KeyError, TypeError) as error:
            forecast_issues[origin.isoformat()] = str(error)
            is_complete = False
        (completed if is_complete else missing).append(origin.isoformat())
    return {
        "forecast_status": RESEARCH_ONLY, "simulated_execution_workspace": simulated,
        "requested_observation_cutoff": cutoff.isoformat(),
        "latest_available_observation_date": latest_obs.isoformat() if latest_obs else None,
        "latest_completed_forecast_origin": completed[-1] if completed else None,
        "rolling_research_observations": observation_rows, "published_forecast_rows": 24 * len(completed),
        "missing_observation_dates": [day.isoformat() for day in days_between((latest_obs or FROZEN_END) + DAY, cutoff)],
        "missing_forecast_origins": missing,
        "observation_integrity_issue": issue, "forecast_integrity_issues": forecast_issues,
        "last_successful_execution": next((r for r in reversed(records) if r["status"] == "success"), None),
        "last_failed_execution": next((r for r in reversed(records) if r["status"] == "failed"), None),
        "last_interrupted_execution": next((r for r in reversed(records) if r["status"] == "running"), None),
    }
