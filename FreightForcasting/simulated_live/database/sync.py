"""Synchronize one authoritative rolling V2 ledger snapshot into an isolated test database."""

import argparse
from contextlib import nullcontext
from datetime import date, datetime, timezone
from decimal import Decimal
import json
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ..provider import canonical_json, object_sha
from ..automation.config import WORKSPACE
from .connection import ResearchTarget, ResearchTargetError
from .ledger_reader import read_snapshot
from .sync_lock import SyncBusy, SyncError, is_transient, manual_write, require_ownership, workflow_connection


LEDGER_ID = "rolling-research-v2"
LOCK_ID = 7615156132001  # Shared with research_001, which serializes schema changes.
OBSERVATIONS = "synthetic_freight_observations"
EXECUTIONS = "pipeline_execution_logs"
AUDITS = "ingestion_runs"
KEYS = {OBSERVATIONS: "record_id", EXECUTIONS: "run_id"}


def _same(source, actual):
    for key, value in source.items():
        stored = actual[key]
        if isinstance(value, Decimal):
            if stored.as_tuple() != value.as_tuple():
                return False
        elif isinstance(value, dict):
            if canonical_json(stored) != canonical_json(value):
                return False
        elif stored != value:
            return False
    return True


def _batches(snapshot):
    observations, executions = snapshot.observations, snapshot.executions
    return (
        ("observations", OBSERVATIONS, observations, snapshot.manifest_digest, snapshot.manifest,
         snapshot.revision, observations[0]["assessment_date"], observations[-1]["assessment_date"]),
        ("execution_logs", EXECUTIONS, executions, object_sha(snapshot.execution_manifest),
         snapshot.execution_manifest, None, min((r["observation_cutoff"] for r in executions), default=None),
         max((r["observation_cutoff"] for r in executions), default=None)),
    )


def _compare(connection, snapshot):
    pending, conflicts, inventories = {}, [], {}
    with connection.cursor(row_factory=dict_row) as cursor:
        for kind, table, records, digest, manifest, _, _, _ in _batches(snapshot):
            key = KEYS[table]
            current = {row[key]: row for row in cursor.execute(
                sql.SQL("SELECT * FROM research.{}").format(sql.Identifier(table))
            ).fetchall()}
            expected = {r[key]: r for r in records}
            pending[kind] = [r for identifier, r in expected.items() if identifier not in current]
            mismatched = [str(identifier) for identifier in expected.keys() & current.keys()
                          if not _same(expected[identifier], current[identifier])]
            extra = [str(identifier) for identifier in current.keys() - expected.keys()]
            if mismatched:
                conflicts.append({"batch": kind, "issue": "stored values or digests differ",
                                  "count": len(mismatched), "keys": sorted(mismatched)[:10]})
            if extra:
                conflicts.append({"batch": kind, "issue": "target holds keys outside this verified source snapshot",
                                  "count": len(extra), "keys": sorted(extra)[:10]})
            committed = cursor.execute("""
                SELECT source_manifest, rows_read, rows_inserted, rows_matched FROM research.ingestion_runs
                WHERE ledger_id = %s AND batch_kind = %s AND source_digest = %s AND status = 'success'
            """, (LEDGER_ID, kind, digest)).fetchone()
            bad_audit = committed and (canonical_json(committed["source_manifest"]) != canonical_json(manifest)
                                      or committed["rows_read"] != len(records)
                                      or committed["rows_inserted"] + committed["rows_matched"] != len(records)
                                      or pending[kind])
            if bad_audit:
                conflicts.append({"batch": kind, "issue": "successful ingestion audit disagrees with the projection"})
            inventories[kind] = {"source_rows": len(records), "stored_rows": len(current),
                                 "matched_rows": len(records) - len(pending[kind]) - len(mismatched),
                                 "missing_rows": len(pending[kind]), "previously_committed": bool(committed)}
            if kind == "observations":
                coverage = set(row["assessment_date"] for row in records)
                days_pending = {row["assessment_date"] for row in pending[kind]}
                inventories[kind].update(
                    source_through=max(coverage).isoformat(),
                    stored_through=max((r["assessment_date"] for r in current.values()), default=date.min).isoformat()
                                   if current else None,
                    missing_dates=sorted(d.isoformat() for d in days_pending),
                    lag_days=len(days_pending),
                )
        audits = cursor.execute("""
            SELECT max(completed_at) FILTER (WHERE status = 'success') AS last_success,
                   max(completed_at) FILTER (WHERE status = 'failed') AS last_failure
            FROM research.ingestion_runs WHERE ledger_id = %s
        """, (LEDGER_ID,)).fetchone()
    return {"source_revision": snapshot.revision, "inventories": inventories, "conflicts": conflicts,
            "last_ledger_success": audits["last_success"].isoformat() if audits["last_success"] else None,
            "last_ledger_failure": audits["last_failure"].isoformat() if audits["last_failure"] else None}, pending


def _insert(connection, table, rows):
    if not rows:
        return
    columns = tuple(rows[0])
    query = sql.SQL("INSERT INTO research.{} ({}) VALUES ({})").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns)),
        sql.SQL(", ").join(sql.Placeholder() for _ in columns),
    )
    with connection.cursor() as cursor:
        cursor.executemany(query, ([Jsonb(r[k]) if isinstance(r[k], dict) else r[k] for k in columns] for r in rows))


def _utc():
    return datetime.now(timezone.utc)


def _audit(batch, start, *, error=None, inserted=0):
    kind, _, records, digest, manifest, revision, first, last = batch
    return {"ingestion_run_id": uuid4(), "ledger_id": LEDGER_ID, "batch_kind": kind, "source_digest": digest,
            "source_manifest": manifest, "revision_id": revision, "coverage_start": first, "coverage_end": last,
            "started_at": start, "completed_at": _utc(), "rows_read": len(records), "rows_inserted": inserted,
            "rows_matched": 0 if error else len(records) - inserted, "status": "failed" if error else "success",
            "error_code": error, "error_detail": "Verified batch transaction rolled back." if error else None}


def _lock(connection, *, owned=False):
    connection.execute("SET TRANSACTION READ WRITE")
    if owned:
        require_ownership(connection)
    if not connection.execute("SELECT pg_try_advisory_xact_lock(%s)", (LOCK_ID,)).fetchone()[0]:
        raise SyncBusy("Another research database sync is in progress. Retry after it completes.")


def _write(target, snapshot, *, connection=None):
    if connection is None:
        with workflow_connection(target.connect) as owned:
            return _write_on_connection(owned, snapshot)
    return _write_on_connection(connection, snapshot)


def _write_on_connection(connection, snapshot):
    start = _utc()
    batches = _batches(snapshot)
    try:
        with connection.transaction():
            _lock(connection, owned=True)
            report, pending = _compare(connection, snapshot)
            if report["conflicts"]:
                raise SyncError("Stored rows or audit records conflict with the verified ledger. Use --status for details.")
            for batch in batches:
                kind, table, records, *_ = batch
                inventory = report["inventories"][kind]
                rows = pending[kind]
                inventory["inserted_rows"] = len(rows)
                if records and not inventory["previously_committed"]:
                    audit = _audit(batch, start, inserted=len(rows))
                    _insert(connection, AUDITS, [audit])
                    if table == OBSERVATIONS:
                        rows = [dict(r, ingestion_run_id=audit["ingestion_run_id"]) for r in rows]
                    _insert(connection, table, rows)
            checked, _ = _compare(connection, snapshot)
            if checked["conflicts"] or any(v["missing_rows"] for v in checked["inventories"].values()):
                raise SyncError("Read-back verification failed. The synchronization transaction was rolled back.")
            report["after"] = checked["inventories"]
            report["last_ledger_success"] = checked["last_ledger_success"]
        return report
    except (SyncBusy, ResearchTargetError):
        # A disconnected COMMIT has an unknown outcome. Resolve it from live rows and audits.
        raise
    except (SyncError, psycopg.Error) as error:
        if isinstance(error, psycopg.Error) and is_transient(error):
            raise
        try:
            with connection.transaction():
                _lock(connection, owned=True)
                code = getattr(error, "sqlstate", None) or type(error).__name__
                _insert(connection, AUDITS, [_audit(batch, start, error=code) for batch in batches])
        except (SyncError, psycopg.Error, ResearchTargetError):
            raise SyncError("Synchronization failed and the separate failed-attempt audit could not be written.") from error
        raise


def synchronize(target, snapshot, mode, *, connection=None, read_only_role=False):
    if mode in ("status", "dry-run"):
        access = (target.connect(read_only_role=True) if read_only_role else target.connect()) if connection is None else nullcontext(connection)
        with access as reader, reader.transaction():
            reader.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            if connection is not None:
                require_ownership(reader)
            report, _ = _compare(reader, snapshot)
        return report | {"mode": mode}
    if mode != "once" or read_only_role:
        raise ValueError("Unknown synchronization mode.")
    if connection is not None:
        return _write(target, snapshot, connection=connection) | {"mode": mode}
    try:
        return _write(target, snapshot) | {"mode": mode}
    except psycopg.Error as error:
        if not is_transient(error):
            raise
        return _write(target, snapshot) | {"mode": mode, "connection_retry": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for option in ("dry-run", "once", "status"):
        modes.add_argument("--" + option, dest="mode", action="store_const", const=option)
    args = parser.parse_args()
    try:
        target = ResearchTarget.from_environment()
        target.check_configuration()
        if args.mode == "once":
            report = manual_write(
                target.connect, lambda: read_snapshot(WORKSPACE),
                lambda snapshot, connection: synchronize(target, snapshot, args.mode, connection=connection),
            )
        else:
            report = synchronize(target, read_snapshot(WORKSPACE), args.mode)
    except SyncBusy as error:
        print(json.dumps({"outcome": "busy", "lock_outcome": "busy", "error": str(error)}))
        return 2
    except psycopg.Error as error:
        state = error.sqlstate or "connection unavailable"
        parser.exit(1, f"Research sync stopped. Database error ({state}). Check the isolated endpoint and retry safely.\n")
    except (ValueError, OSError, TypeError, KeyError) as error:
        if isinstance(error, (SyncError, ResearchTargetError)) or type(error) is ValueError:
            message = str(error)
        else:
            message = "Ledger verification failed. Check the published revision and its permissions."
        parser.exit(1, f"Research sync stopped. {message}\n")
    print(json.dumps(report, sort_keys=True, indent=2))
    return 1 if report["conflicts"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
