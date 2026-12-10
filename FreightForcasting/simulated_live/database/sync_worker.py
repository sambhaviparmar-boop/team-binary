"""Synchronize verified rolling research data into a disposable database."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
import json
from pathlib import Path
from random import uniform
from time import sleep
from uuid import uuid4

import psycopg
from psycopg.conninfo import conninfo_to_dict

from ..automation.config import FROZEN_END, WORKSPACE
from .connection import ResearchTarget, ResearchTargetError, TEST_DATABASE
from .forecast_ledger_reader import read_synchronization_snapshot
from .forecast_sync import (
    ArchiveConflict, archive_connection, environment_target, synchronize_forecasts, verify_archive_role,
)
from .ledger_reader import ForecastIntegrityError
from .sync import synchronize
from .sync_lock import OwnershipLost, SyncBusy, SyncError, is_transient, require_ownership, workflow_connection


MODES = ("dry-run", "once", "status")
EXIT_CODES = {
    "synchronized": 0, "up_to_date": 0, "pending": 0, "integrity_conflict": 1,
    "partially_synchronized": 1, "retry_exhausted": 1, "failed": 1, "busy": 2,
}
STAGES = ("snapshot", "observation_and_execution_sync", "forecast_archive", "verification")


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = 3
    initial_seconds: float = 0.25
    maximum_seconds: float = 4.0

    def __post_init__(self):
        if (type(self.max_retries) is not int or not 0 <= self.max_retries <= 8
                or not math.isfinite(self.initial_seconds) or not math.isfinite(self.maximum_seconds)
                or not 0 <= self.initial_seconds <= self.maximum_seconds <= 60):
            raise ValueError("Use 0?8 retries and a finite backoff window between 0 and 60 seconds.")

    def wait(self, retry_number):
        sleep(uniform(0, min(self.maximum_seconds, self.initial_seconds * 2 ** (retry_number - 1))))


def _timestamp():
    return datetime.now(timezone.utc).isoformat()



def _status(mode):
    return {
        "mode": mode,
        "worker_run_id": str(uuid4()),
        "started_at": _timestamp(),
        "completed_at": None,
        "retry_count": 0,
        "lock_outcome": "not_requested" if mode != "once" else "not_acquired",
        "lock_losses": 0,
        "error_classification": None,
        "recovery_outcome": "not_needed",
        "completed_stages": [],
        "pending_stages": list(STAGES),
        "matched": {"observations": 0, "execution_logs": 0, "forecasts": 0},
        "outcome": "failed",
        "stage": "target",
        "research_database": None,
        "latest_verified_observation_date": None,
        "latest_committed_observation_date": None,
        "latest_finalized_forecast_origin": None,
        "latest_archived_forecast_origin": None,
        "missing_observation_count": None,
        "missing_execution_record_count": None,
        "missing_forecast_count": None,
        "pending_publication_origins": [],
        "pending_archive_origins": [],
        "pending_execution_origins": [],
        "last_successful_synchronization": None,
        "inserted": {"observations": 0, "execution_logs": 0, "forecasts": 0},
        "integrity_conflicts": [],
    }


def _source_status(result, snapshot, publications):
    through = snapshot.observations[-1]["assessment_date"]
    origins = {item.metadata["forecast_origin"] for item in publications}
    result.update(
        source_revision=snapshot.revision,
        latest_verified_observation_date=through.isoformat(),
        latest_finalized_forecast_origin=max(origins).isoformat() if origins else None,
        pending_publication_origins=[
            origin.isoformat()
            for offset in range(1, (through - FROZEN_END).days + 2)
            if (origin := FROZEN_END + timedelta(days=offset)) not in origins
        ],
    )


def _ledger_status(result, report):
    observations = report.get("after", report["inventories"])["observations"]
    executions = report.get("after", report["inventories"])["execution_logs"]
    result.update(
        latest_committed_observation_date=observations["stored_through"],
        missing_observation_count=observations["missing_rows"],
        missing_execution_record_count=executions["missing_rows"],
    )
    for kind, counts in (("observations", observations), ("execution_logs", executions)):
        result["matched"][kind] = counts.get("matched_rows", 0) - result["inserted"][kind]
    if result["mode"] == "status":
        result["ledger_audit"] = {"success": report["last_ledger_success"], "failed": report["last_ledger_failure"]}


def _targets(research, forecast, worker, *, read_only_role=False):
    if read_only_role:
        with research.connect(read_only_role=True):
            return {"name": TEST_DATABASE, "system_id": research.system_id}
    targets = (research, forecast) if worker is None else (research, forecast, worker)
    for target in targets:
        target.check_configuration()
    endpoints = {(target.system_id, target.canonical_system_id, conninfo_to_dict(target.url)["port"])
                 for target in targets}
    if len(endpoints) != 1:
        raise ResearchTargetError("Research roles must use the same verified database and endpoint.")
    with research.connect(), archive_connection(forecast, writer=True):
        return {"name": TEST_DATABASE, "system_id": research.system_id}


def _complete(result, stage):
    if stage not in result["completed_stages"]:
        result["completed_stages"].append(stage)


def _ledger(result, target, snapshot, connection, *, read_only_role=False):
    result["stage"] = "observation_and_execution_sync"
    mode = result["mode"] if connection is None else ("status" if result["retry_count"] else "once")
    if connection is None:
        report = synchronize(target, snapshot, mode, read_only_role=read_only_role)
    else:
        report = synchronize(target, snapshot, mode, connection=connection)
    if report["conflicts"]:
        _ledger_status(result, report)
        result.update(outcome="integrity_conflict", error_classification="integrity",
                      integrity_conflicts=report["conflicts"])
        return None
    if connection is not None and mode == "status" and any(
        value["missing_rows"] or (value.get("source_rows") and not value.get("previously_committed"))
        for value in report["inventories"].values()
    ):
        report = synchronize(target, snapshot, "once", connection=connection)
    for kind, counts in report["inventories"].items():
        result["inserted"][kind] += counts.get("inserted_rows", 0)
    _ledger_status(result, report)
    if connection is not None and (result["missing_observation_count"] or result["missing_execution_record_count"]):
        raise SyncError("Committed observation or execution evidence is incomplete.")
    if not result["missing_observation_count"] and not result["missing_execution_record_count"]:
        _complete(result, "observation_and_execution_sync")
    return report


def _archive_status(result, report, ledger, publications):
    result.update(
        latest_archived_forecast_origin=report["archived_through"],
        missing_forecast_count=report["missing_rows"],
        pending_archive_origins=report["pending_origins"],
        pending_execution_origins=report["pending_execution_origins"],
        last_successful_synchronization=(
            report["last_archive_success"] if publications else ledger.get("last_ledger_success")
        ),
    )
    result["matched"]["forecasts"] = report["matched_rows"] - result["inserted"]["forecasts"]
    if result["mode"] == "status":
        pending = set(report["pending_origins"])
        oldest = min((item.metadata["available_at"] for item in publications
                      if item.metadata["forecast_origin"].isoformat() in pending), default=None)
        result.update(
            oldest_pending_publication_available_at=oldest.isoformat() if oldest else None,
            workflow_active=report["workflow_active"],
            archive_audit={"success": report["last_archive_success"], "failed": report["last_archive_failure"]},
        )


def _archive(result, target, publications, ledger, connection, *, read_only_role=False):
    result["stage"] = "forecast_archive"
    mode = result["mode"] if connection is None else "status"
    if connection is None:
        report = synchronize_forecasts(target, publications, mode=mode, preview_pending_links=True,
                                       read_only_role=read_only_role)
    else:
        report = synchronize_forecasts(target, publications, mode=mode, connection=connection)
        _archive_status(result, report, ledger, publications)
        for origin in report["pending_origins"]:
            written = synchronize_forecasts(target, publications, connection=connection, origin=origin)
            inserted = written["inserted_rows"]
            result["inserted"]["forecasts"] += inserted
            result["missing_forecast_count"] -= inserted
            result["pending_archive_origins"] = [item for item in result["pending_archive_origins"] if item != origin]
            result["latest_archived_forecast_origin"] = max(result["latest_archived_forecast_origin"] or "", origin)
        result["stage"] = "verification"
        report = synchronize_forecasts(target, publications, mode="status", connection=connection)
        if report["missing_rows"]:
            raise ArchiveConflict("Final archive verification found missing forecast rows.")

    _archive_status(result, report, ledger, publications)
    if not report['missing_rows']:
        _complete(result, 'forecast_archive')


def run_worker(research_target, forecast_target, workspace=WORKSPACE, *, mode, now=None,
               worker_target=None, retry_policy=RetryPolicy(), read_only_role=False):
    """Reconcile a single verified snapshot. Retries never replace a captured snapshot."""
    if mode not in MODES or (read_only_role and (mode != "status" or research_target != forecast_target)):
        raise ValueError("Unknown research worker mode.")
    if mode == "once" and worker_target is None:
        worker_target = environment_target("FREIGHTIQ_RESEARCH_WORKER_URL")
    result = _status(mode)
    captured = None
    authorizes_target = False

    def reconcile(connection):
        nonlocal captured
        result["stage"] = "snapshot"
        if captured is None:
            captured = read_synchronization_snapshot(workspace, now=now)
        if connection is not None:
            require_ownership(connection)
        snapshot, publications = captured
        _source_status(result, snapshot, publications)
        _complete(result, "snapshot")
        ledger = _ledger(result, research_target, snapshot, connection, read_only_role=read_only_role)
        if ledger is None:
            return
        _archive(result, forecast_target, publications, ledger, connection, read_only_role=read_only_role)
        if connection is not None:
            checked = synchronize(research_target, snapshot, "status", connection=connection)
            _ledger_status(result, checked)
            if checked["conflicts"] or result["missing_observation_count"] or result["missing_execution_record_count"]:
                raise SyncError("Final ledger verification found missing or conflicting research records.")
            require_ownership(connection)
        _complete(result, "verification")
        if result["retry_count"]:
            result["recovery_outcome"] = "snapshot_reconciled"
        elif connection is not None and result["inserted"]["forecasts"] and not (
            result["inserted"]["observations"] or result["inserted"]["execution_logs"]
        ):
            result["recovery_outcome"] = "resumed_archive"
        if any(result["inserted"].values()):
            outcome = "synchronized"
        elif any(result[name] for name in (
            "missing_observation_count", "missing_execution_record_count",
            "missing_forecast_count", "pending_publication_origins",
        )):
            outcome = "pending"
        else:
            outcome = "up_to_date"
        result.update(stage="complete", outcome=outcome, error_classification=None)
        result.pop("error", None)

    try:
        for attempt in range(retry_policy.max_retries + 1):
            try:
                if not authorizes_target:
                    result["stage"] = "target"
                    result["research_database"] = _targets(research_target, forecast_target, worker_target,
                                                          read_only_role=read_only_role)
                    authorizes_target = True
                if mode == "once":
                    with workflow_connection(worker_target.connect) as owner:
                        result["lock_outcome"] = "acquired"
                        verify_archive_role(owner, worker_target, writer=True, combined=True)
                        reconcile(owner)
                    result["lock_outcome"] = "released"
                else:
                    reconcile(None)
                break
            except psycopg.Error as error:
                if result["lock_outcome"] == "acquired":
                    state = error.sqlstate
                    lost = (isinstance(error, OwnershipLost) or bool(state and state.startswith("08"))
                            or state in {"57P01", "57P02", "57P03"}
                            or (state is None and isinstance(error, psycopg.OperationalError)))
                    if lost:
                        result["lock_losses"] += 1
                    result["lock_outcome"] = "lost" if lost else "released"
                if not is_transient(error):
                    result.update(error_classification="database_rejected",
                                  error=f"Research database operation was rejected ({error.sqlstate or 'configuration'}).")
                    break
                result.update(error_classification="transient_database",
                              error=f"Research database interrupted ({error.sqlstate or 'connection unavailable'}).")
                if attempt == retry_policy.max_retries:
                    result.update(outcome="retry_exhausted", recovery_outcome="reconciliation_required")
                    break
                result["retry_count"] += 1
                result["recovery_outcome"] = "reconciling"
                retry_policy.wait(result["retry_count"])
    except ForecastIntegrityError as error:
        result.update(outcome="integrity_conflict", error_classification="integrity",
                      integrity_conflicts=[{"origin": error.origin, "artifact": error.artifact}])
    except SyncBusy:
        result.update(outcome="busy", lock_outcome="busy", error_classification="concurrency",
                      error="Another research synchronization holds a required lock.")
    except (SyncError, ArchiveConflict) as error:
        result.update(outcome="integrity_conflict", error_classification="integrity",
                      integrity_conflicts=[{"stage": result["stage"], "issue": str(error)}])
    except ResearchTargetError as error:
        result.update(error_classification="target_rejected", error=str(error))
    except (ValueError, OSError, KeyError, TypeError):
        result.update(error_classification="source_verification",
                      error="Could not verify a stable source ledger or its publication evidence.")
    finally:
        if result["lock_outcome"] == "acquired":
            result["lock_outcome"] = "released"
        if result["outcome"] == "failed" and mode == "once" and (
            "observation_and_execution_sync" in result["completed_stages"] or any(result["inserted"].values())
        ):
            result["outcome"] = "partially_synchronized"
        if result["outcome"] in ("integrity_conflict", "busy") and result["retry_count"]:
            result["recovery_outcome"] = "reconciliation_blocked"
        result["pending_stages"] = [stage for stage in STAGES if stage not in result["completed_stages"]]
        result["completed_at"] = _timestamp()
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in MODES:
        modes.add_argument("--" + mode, dest="mode", action="store_const", const=mode)
    parser.add_argument("--workspace", type=Path, default=WORKSPACE)
    parser.add_argument("--max-retries", type=int, default=RetryPolicy.max_retries)
    parser.add_argument("--retry-initial-seconds", type=float, default=RetryPolicy.initial_seconds)
    parser.add_argument("--retry-maximum-seconds", type=float, default=RetryPolicy.maximum_seconds)
    args = parser.parse_args(argv)
    try:
        policy = RetryPolicy(args.max_retries, args.retry_initial_seconds, args.retry_maximum_seconds)
    except ValueError as error:
        parser.error(str(error))
    result = run_worker(
        ResearchTarget.from_environment(), environment_target("FREIGHTIQ_FORECAST_SYNC_URL"),
        args.workspace, mode=args.mode, retry_policy=policy,
    )
    print(json.dumps(result, sort_keys=True, indent=2))
    return EXIT_CODES[result["outcome"]]


if __name__ == "__main__":
    raise SystemExit(main())
