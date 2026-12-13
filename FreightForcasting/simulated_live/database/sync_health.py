"""Read-only health contract for the research synchronization worker."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from ..automation.config import WORKSPACE
from .connection import ResearchTarget
from .forecast_sync import environment_target
from .sync_worker import RetryPolicy, run_worker


@dataclass(frozen=True)
class HealthThresholds:
    archive_stale_minutes: int = 120
    sync_stale_minutes: int = 2160

    def __post_init__(self):
        if any(type(value) is not int or value <= 0 for value in (
            self.archive_stale_minutes, self.sync_stale_minutes,
        )):
            raise ValueError("Health thresholds must be positive whole minutes.")


def _age(now, timestamp):
    if timestamp is None:
        return None
    return max(0.0, (now - datetime.fromisoformat(timestamp)).total_seconds())


def _latest_audit(status):
    events = []
    for stage in ("ledger", "archive"):
        for outcome, timestamp in status.get(stage + "_audit", {}).items():
            if timestamp is not None:
                events.append((datetime.fromisoformat(timestamp), outcome == "failed", stage, outcome))
    if not events:
        return {"outcome": "unknown", "at": None, "stage": None}
    instant, _, stage, outcome = max(events)
    return {"outcome": outcome, "at": instant.isoformat(), "stage": stage}


def _classify(status, active, audit, archive_age, sync_age, thresholds):
    problem = status["error_classification"]
    if problem == "integrity":
        return "CONFLICT", "integrity_conflict"
    if problem in ("target_rejected", "transient_database", "database_rejected"):
        return "UNAVAILABLE", "database_unavailable"
    if problem is not None:
        return "UNAVAILABLE", "source_unavailable"
    if active:
        if audit["outcome"] == "failed":
            return "RECOVERING", "running_after_failure"
        return "PENDING", "synchronization_running"
    if audit["outcome"] == "failed":
        return "STALE", "synchronization_failed"
    if archive_age is not None and archive_age >= thresholds.archive_stale_minutes * 60:
        return "STALE", "archive_lag"
    if sync_age is not None and sync_age >= thresholds.sync_stale_minutes * 60:
        return "STALE", "last_success_too_old"
    if status["pending_archive_origins"]:
        return "PENDING", "awaiting_archive"
    if status["pending_publication_origins"]:
        return "PENDING", "awaiting_publication"
    if status["missing_observation_count"] or status["missing_execution_record_count"]:
        return "PENDING", "awaiting_ledger_sync"
    if sync_age is None:
        return "PENDING", "no_success_evidence"
    return "HEALTHY", "synchronized"


def health_report(research_target, forecast_target, workspace=WORKSPACE, *, thresholds=HealthThresholds(), now=None,
                  read_only_role=False):
    """Inspect verified publications and research database state without write ownership."""
    if now is not None and now.utcoffset() is None:
        raise ValueError("Health evaluation time must include a timezone offset.")
    status = run_worker(research_target, forecast_target, workspace, mode="status", retry_policy=RetryPolicy(0),
                        read_only_role=read_only_role)
    observed_at = (now if now is not None else datetime.now(timezone.utc)).astimezone(timezone.utc)
    active = status.get("workflow_active")
    audit = _latest_audit(status)
    oldest = status.get("oldest_pending_publication_available_at")
    last_success = status["last_successful_synchronization"]
    archive_age, sync_age = (_age(observed_at, value) for value in (oldest, last_success))
    state, reason = _classify(status, active, audit, archive_age, sync_age, thresholds)
    problem = status["error_classification"]
    connectivity = "unavailable" if problem == "transient_database" else (
        "available" if status["research_database"] is not None else "unverified"
    )
    return {
        "schema_version": 1,
        "observed_at": observed_at.isoformat(),
        "state": state,
        "reason": reason,
        "database_connectivity": connectivity,
        "latest_available_observation_date": status["latest_verified_observation_date"],
        "latest_synchronized_observation_date": status["latest_committed_observation_date"],
        "latest_finalized_forecast_origin": status["latest_finalized_forecast_origin"],
        "latest_archived_forecast_origin": status["latest_archived_forecast_origin"],
        "missing_observation_count": status["missing_observation_count"],
        "missing_execution_record_count": status["missing_execution_record_count"],
        "missing_forecast_count": status["missing_forecast_count"],
        "pending_publication_origins": status["pending_publication_origins"] if "source_revision" in status else None,
        "pending_archive_origins": status["pending_archive_origins"] if status["missing_forecast_count"] is not None else None,
        "oldest_pending_finalized_publication_available_at": oldest,
        "oldest_pending_finalized_publication_age_seconds": archive_age,
        "last_successful_synchronization": last_success,
        "seconds_since_last_successful_synchronization": sync_age,
        "latest_known_synchronization_outcome": audit,
        "workflow_lock_held": active,
        "historical_retry_count": None,
        "historical_lock_contention_count": None,
        "unresolved_integrity_conflicts": status["integrity_conflicts"],
        "thresholds_minutes": {"archive": thresholds.archive_stale_minutes, "last_success": thresholds.sync_stale_minutes},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=WORKSPACE)
    parser.add_argument("--archive-stale-minutes", type=int, default=HealthThresholds.archive_stale_minutes)
    parser.add_argument("--sync-stale-minutes", type=int, default=HealthThresholds.sync_stale_minutes)
    args = parser.parse_args(argv)
    try:
        thresholds = HealthThresholds(args.archive_stale_minutes, args.sync_stale_minutes)
    except ValueError as error:
        parser.error(str(error))
    reader = environment_target("FREIGHTIQ_RESEARCH_HEALTH_URL") if os.environ.get("FREIGHTIQ_RESEARCH_HEALTH_URL") else None
    report = health_report(
        reader or ResearchTarget.from_environment(), reader or environment_target("FREIGHTIQ_FORECAST_SYNC_URL"),
        args.workspace, thresholds=thresholds, read_only_role=reader is not None,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(report["state"] in ("STALE", "CONFLICT", "UNAVAILABLE"))


if __name__ == "__main__":
    raise SystemExit(main())
