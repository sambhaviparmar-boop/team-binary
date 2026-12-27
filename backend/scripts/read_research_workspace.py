"""Read existing authenticated evidence in its original environment; never publish.

Invoked by the dashboard adapter with server-controlled workspace configuration.
Only whitelisted health/projection credentials are selected; no writer is used.
Output is a private pipe to the backend, not an HTTP or logging surface.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys


def scheduler_state():
    now = datetime.now(timezone.utc).isoformat()
    names = [("publisher", "00:15"), ("synchronizer", "00:30")]
    try:
        command = r"""$p = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {$_.Name -match '^python(w)?\.exe$'}); [ordered]@{publisher=@($p | Where-Object {$_.CommandLine -match 'FreightForcasting\.(automation|simulated_live\.automation)\.scheduler'}).Count; synchronizer=@($p | Where-Object {$_.CommandLine -match 'FreightForcasting\.simulated_live\.database\.sync_scheduler'}).Count} | ConvertTo-Json -Compress"""
        result = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True, timeout=20)
        if result.returncode:
            raise ValueError("Scheduler inventory unavailable")
        counts = json.loads(result.stdout)
        return [{"name": name, "configured_local_time": schedule, "timezone": "Asia/Kolkata",
                 "status": "running" if counts[name] else "not_running", "checked_at": now, "next_execution": None} for name, schedule in names]
    except Exception:
        return [{"name": name, "configured_local_time": schedule, "timezone": "Asia/Kolkata", "status": "unknown", "checked_at": now, "next_execution": None} for name, schedule in names]


def read(root, query):
    # The parent verifies production-source equivalence before invoking this file.
    sys.path.insert(0, str(root))
    sys.path.append(str(Path(__file__).resolve().parents[2]))
    from dotenv import dotenv_values
    from FreightForcasting.automation.observations import build_generator
    from FreightForcasting.simulated_live.database.forecast_ledger_reader import read_synchronization_snapshot
    from FreightForcasting.simulated_live.database.connection import ResearchTarget
    from FreightForcasting.simulated_live.database.forecast_projection import ForecastProjection
    from FreightForcasting.simulated_live.database.sync_health import health_report
    from FreightForcasting.simulated_live.provider import file_sha
    from FreightForcasting.simulated_live.inference import MODEL_SHA, CALIBRATION_SHA
    from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH
    from backend.app.services.research_selection import eligible_forecasts

    build_generator()  # Verifies pins and constructs provider; generates nothing.
    if file_sha(CAPESIZE_MODEL_PATH) != MODEL_SHA or file_sha(CAPESIZE_MODEL_PATH.with_suffix(".interval_calibration.json")) != CALIBRATION_SHA:
        raise ValueError("Frozen model identifiers failed verification")
    snapshot, publications = read_synchronization_snapshot()
    observations = []
    for row in snapshot.observations:
        # No exact seed commit instant exists. Use a conservative verified
        # finalized success covering the day, never a file modification time.
        witnesses = [run["completed_at"] for run in snapshot.executions
                     if run["status"] == "success" and run["validation_status"] == "structural_pass"
                     and run["completed_at"] is not None and run["observation_cutoff"] >= row["assessment_date"]]
        if not witnesses:
            continue
        observations.append({key: row[key] for key in ("assessment_date", "route_id", "vessel_class", "commodity", "origin_port", "destination_port")} |
                            {"rate": row["freight_rate_usd_per_tonne"], "available_at": min(witnesses)})
    forecasts = []
    for publication in publications:
        for row in publication.rows:
            forecasts.append(dict(row) | {key: publication.metadata[key] for key in ("available_at", "availability_basis", "manifest_sha256")})

    cutoff = datetime.fromisoformat(query["decision_cutoff"])
    selected = eligible_forecasts(forecasts, cutoff, origin=date.fromisoformat(query["origin"]) if query.get("origin") else None,
                                  horizon=query["horizon_days"], filters={key: query.get(key) for key in ("route_id", "vessel_class", "commodity")})
    # Keep credentials in local objects only. Do not export even reader DSNs.
    health_config = dotenv_values(root / ".env.research", interpolate=False)
    try:
        projection_config = dotenv_values(root / ".env.research-projection", interpolate=False)
    except OSError:
        # The readable, existing runtime file already supplies this same
        # separately provisioned reader. Do not change any file ACL to read it.
        projection_config = health_config
    target = ResearchTarget(*(projection_config.get(key, "") for key in (
        "FREIGHTIQ_FORECAST_PROJECTION_URL", "FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID", "FREIGHTIQ_CANONICAL_SYSTEM_ID")))
    projection_verified = []
    warnings = []
    if selected:
        try:
            projection = ForecastProjection(target)
            for row in selected:
                result = projection.select(scenario=tuple(row[key] for key in ("route_id", "vessel_class", "commodity")),
                    origin=row["forecast_origin"], horizon_days=row["horizon_days"],
                    planning_as_of=datetime.fromisoformat(row["eligibility_cutoff"]))
                if result["manifest_sha256"] != row["manifest_sha256"] or any(result[key] != row[key] for key in ("forecast_id", "q10", "q50", "q90", "available_at")):
                    raise ValueError("Projection differs from the authenticated publication")
                projection_verified.append(row["forecast_id"])
        except Exception:
            projection_verified = []
            warnings.append("Research projection cross-check is unavailable or disagrees; forecast values are withheld. Authenticated filesystem observations remain a separate read source.")

    health_target = ResearchTarget(*(health_config.get(key, "") for key in (
        "FREIGHTIQ_RESEARCH_HEALTH_URL", "FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID", "FREIGHTIQ_CANONICAL_SYSTEM_ID")))
    try:
        health = health_report(health_target, health_target, read_only_role=True)
    except Exception:
        health = {"state": "UNAVAILABLE", "database_connectivity": "unverified"}
        warnings.append("Read-only synchronization health could not be verified.")
    return {"revision": snapshot.revision, "manifest_sha256": snapshot.manifest_digest, "observations": observations,
            "forecasts": [{key: row[key] for key in ("route_id", "vessel_class", "commodity", "origin_port", "destination_port", "forecast_id", "forecast_origin", "observation_cutoff", "target_date", "horizon_days", "q10", "q50", "q90", "available_at", "generated_at_utc", "availability_basis", "manifest_sha256", "model_version", "model_checksum", "calibration_checksum", "input_snapshot_checksum", "execution_kind")} for row in forecasts],
            "projection_verified_ids": projection_verified, "health": health, "schedulers": scheduler_state(),
            "latest_successful_publication_run": max((run["completed_at"] for run in snapshot.executions if run["status"] == "success" and run["payload"]["forecasts"]), default=None),
            "warnings": warnings}


def encode(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError("Unsupported research transport value")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        request = json.load(sys.stdin)
        payload = read(Path(sys.argv[1]).resolve(), request)
        print(json.dumps({"ok": True, "data": payload}, default=encode))
    except Exception as error:
        # Never print raw exceptions, tracebacks, connection settings or paths.
        print(json.dumps({"ok": False, "error_type": type(error).__name__}))
        raise SystemExit(1)
