"""Manually archive verified, sealed forecasts in an explicitly isolated research database."""

import argparse
from contextlib import contextmanager, nullcontext
from hashlib import sha256
import json
import os
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from ..provider import object_sha
from .connection import ResearchTarget, ResearchTargetError, TEST_DATABASE, connection_failure
from .forecast_ledger_reader import publication_bytes, read_forecast_publications
from .sync import _insert, _lock, _same, _utc
from .sync_lock import (
    SyncBusy, is_transient, manual_write, require_ownership, workflow_connection, workflow_lock_held,
)


ARCHIVE = "freight_forecasts"
AUDIT = "forecast_archive_runs"
VIEW = "sprint3_forecast_projection"
EXECUTIONS = "pipeline_execution_logs"


class ArchiveConflict(ValueError):
    pass


def environment_target(variable):
    return ResearchTarget(os.environ.get(variable, ""), os.environ.get("FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID", ""),
                          os.environ.get("FREIGHTIQ_CANONICAL_SYSTEM_ID", ""))


@contextmanager
def archive_connection(target, *, writer):
    target.check_configuration()
    try:
        connection = psycopg.connect(
            target.url, hostaddr="127.0.0.1", autocommit=True, connect_timeout=5,
            options="-c default_transaction_read_only=on -c search_path=pg_catalog -c statement_timeout=30000",
            application_name="freightiq-forecast-archive",
        )
    except psycopg.Error as error:
        raise connection_failure(error) from None
    with connection:
        verify_archive_role(connection, target, writer=writer)
        yield connection


def verify_archive_role(connection, target, *, writer, combined=False):
    try:
        identity = connection.execute("""
            SELECT current_database(), control.system_identifier::text,
                   NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls),
                   NOT pg_has_role(r.oid, d.datdba, 'MEMBER'),
                   NOT (has_schema_privilege('research', 'CREATE') OR has_schema_privilege('public', 'CREATE'))
            FROM pg_control_system() AS control
            JOIN pg_database AS d ON d.datname = current_database()
            JOIN pg_roles AS r ON r.rolname = current_user
        """).fetchone()
        if identity != (TEST_DATABASE, target.system_id, True, True, True):
            raise ResearchTargetError("The database identity or least-privilege role could not be verified.")
        tables = (ARCHIVE, AUDIT, EXECUTIONS, VIEW)
        grants = connection.execute("""
            SELECT has_table_privilege(relation, 'SELECT'), has_table_privilege(relation, 'INSERT'),
                   has_table_privilege(relation, 'UPDATE') OR has_table_privilege(relation, 'DELETE')
                       OR has_table_privilege(relation, 'TRUNCATE')
            FROM unnest(%s::text[]) WITH ORDINALITY AS t(relation, ordinal) ORDER BY ordinal
        """, ([f"research.{table}" for table in tables],)).fetchall()
        expected = ([(True, True, False), (True, True, False), (True, False, False)]
                    if writer else [(False, False, False)] * 3)
        if combined:
            expected[2] = (True, True, False)
        if grants[:3] != expected or (not writer and grants[3] != (True, False, False)):
            raise ResearchTargetError("Use the separately granted archive writer or projection-only reader.")
    except psycopg.OperationalError as error:
        raise connection_failure(error) from None
    except psycopg.Error:
        raise ResearchTargetError("Could not verify archive permissions or database identity.") from None


def _verify_execution_links(connection, publication, *, allow_missing=False):
    linked = connection.execute("""
        SELECT run_id, completed_at, payload, payload_sha256 FROM research.pipeline_execution_logs
        WHERE run_id = ANY(%s)
    """, (list(publication.execution_digests),)).fetchall()
    origin = publication.metadata["forecast_origin"]
    missing = publication.execution_digests.keys() - {key for key, *_ in linked}
    if (missing and not allow_missing) or any(
        publication.execution_digests[key] != digest or object_sha(payload) != digest
        for key, _, payload, digest in linked
    ):
        raise ArchiveConflict(
            f"Synchronize the exact original and availability execution logs before importing forecasts for {origin}."
        )
    availability = {key: completed for key, completed, _, _ in linked}
    proof = publication.metadata["availability_run_id"]
    if proof in availability and availability[proof] != publication.metadata["available_at"]:
        raise ArchiveConflict(f"The stored availability evidence for {origin} disagrees with its source execution.")
    return bool(missing)


def _existing(connection, publication):
    origin = publication.metadata["forecast_origin"]
    with connection.cursor(row_factory=dict_row) as cursor:
        batch = cursor.execute("""
            SELECT * FROM research.forecast_archive_runs WHERE forecast_origin = %s AND status = 'success'
        """, (origin,)).fetchone()
        rows = cursor.execute("""
            SELECT * FROM research.freight_forecasts WHERE forecast_origin = %s ORDER BY publication_index
        """, (origin,)).fetchall()
        if batch is None:
            conflicts = cursor.execute("""
                SELECT EXISTS (SELECT 1 FROM research.freight_forecasts WHERE forecast_id = ANY(%s))
            """, ([row["forecast_id"] for row in publication.rows],)).fetchone()["exists"]
            if rows or conflicts:
                raise ArchiveConflict(f"Conflicting archive forecast IDs or scenario-date keys for {origin}.")
            return False
        if not _same(publication.metadata, batch) or len(rows) != len(publication.rows) or any(
            row["ingestion_run_id"] != batch["ingestion_run_id"] or not _same(expected, row)
            for expected, row in zip(publication.rows, rows, strict=True)
        ):
            raise ArchiveConflict(f"Conflicting archive content or publication identity for {origin}.")
        expected = publication.metadata
        exports, manifest, seal = publication_bytes(origin, [row["published_payload"] for row in rows])
        if (sha256(manifest).hexdigest() != expected["manifest_sha256"] or seal != expected["seal_sha256"]
                or sha256(exports["forecasts.csv"]).hexdigest() != expected["csv_sha256"]
                or sha256(exports["forecasts.json"]).hexdigest() != expected["json_sha256"]):
            raise ArchiveConflict(f"Persisted rows cannot reproduce the original forecast publication for {origin}.")
        return True


def _audit(publication, started, *, failure=None):
    return publication.metadata | {
        "ingestion_run_id": uuid4(), "started_at": started, "completed_at": _utc(),
        "status": "failed" if failure else "success", "rows_inserted": 0 if failure else len(publication.rows),
        "error_code": failure,
    }


def _report(connection, publications, *, write=False):
    if write:
        _lock(connection, owned=True)
    listed = {batch.metadata["forecast_origin"] for batch in publications}
    audit_by_origin = dict(connection.execute("""
        SELECT forecast_origin, completed_at FROM research.forecast_archive_runs WHERE status = 'success'
    """).fetchall())
    committed = set(audit_by_origin)
    if committed - listed:
        raise ArchiveConflict("The target has archived origins outside the verified source snapshot.")
    report = {"source_origins": len(listed), "source_rows": sum(len(b.rows) for b in publications),
              "archived_origins": len(committed), "matched_rows": 0, "missing_rows": 0, "inserted_rows": 0}
    if not write:
        last_failure = connection.execute("""
            SELECT max(completed_at) FROM research.forecast_archive_runs WHERE status = 'failed'
        """).fetchone()[0]
        report.update(
            archived_through=max(committed).isoformat() if committed else None,
            last_archive_success=max(audit_by_origin.values()).isoformat() if committed else None,
            last_archive_failure=last_failure.isoformat() if last_failure else None,
            workflow_active=workflow_lock_held(connection),
        )
    return report


def _write(target, publications, *, connection=None, origin=None):
    if connection is None:
        with workflow_connection(lambda: archive_connection(target, writer=True)) as owned:
            return _write_on_connection(owned, publications, origin)
    return _write_on_connection(connection, publications, origin)


def _write_on_connection(connection, publications, origin):
    started = _utc()
    active = None
    try:
        with connection.transaction():
            report = _report(connection, publications, write=True)
            for batch in publications:
                if origin is not None and batch.metadata["forecast_origin"].isoformat() != origin:
                    continue
                active = batch
                _verify_execution_links(connection, batch)
                if _existing(connection, batch):
                    report["matched_rows"] += len(batch.rows)
                    continue
                audit = _audit(batch, started)
                _insert(connection, AUDIT, [audit])
                _insert(connection, ARCHIVE, [row | {"ingestion_run_id": audit["ingestion_run_id"]} for row in batch.rows])
                if not _existing(connection, batch):
                    raise ArchiveConflict("Forecast archive read-back verification failed.")
                report["inserted_rows"] += len(batch.rows)
                report["archived_origins"] += 1
        return report
    except (SyncBusy, ResearchTargetError):
        raise
    except (ArchiveConflict, psycopg.Error) as error:
        if isinstance(error, psycopg.Error) and is_transient(error):
            raise
        if active is not None:
            try:
                with connection.transaction():
                    _lock(connection, owned=True)
                    _insert(connection, AUDIT, [_audit(active, started, failure=getattr(error, "sqlstate", None)
                                                      or type(error).__name__)])
            except (psycopg.Error, SyncBusy, ResearchTargetError):
                raise ArchiveConflict("Archive transaction failed and its separate audit could not be written.") from error
        raise


def synchronize_forecasts(target, publications, *, mode="once", preview_pending_links=False, connection=None, origin=None,
                          read_only_role=False):
    if preview_pending_links and mode not in ("status", "dry-run"):
        raise ValueError("Pending execution evidence is supported only for read-only archive previews.")
    if len({batch.metadata["forecast_origin"] for batch in publications}) != len(publications):
        raise ArchiveConflict("Forecast snapshot repeats a publication origin.")
    if mode in ("status", "dry-run"):
        access = (target.connect(read_only_role=True) if read_only_role else archive_connection(target, writer=True)) if connection is None else nullcontext(connection)
        with access as reader, reader.transaction():
            reader.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            if connection is not None:
                require_ownership(reader)
            report = _report(reader, publications)
            pending, pending_links = [], []
            for batch in publications:
                existing = _existing(reader, batch)
                missing_link = _verify_execution_links(
                    reader, batch, allow_missing=preview_pending_links and not existing,
                )
                if not existing:
                    origin = batch.metadata["forecast_origin"].isoformat()
                    pending.append(origin)
                    if missing_link:
                        pending_links.append(origin)
                report["matched_rows" if existing else "missing_rows"] += len(batch.rows)
        return report | {"mode": mode, "pending_origins": pending, "pending_execution_origins": pending_links}
    if mode != "once" or read_only_role:
        raise ValueError("Unknown forecast synchronization mode.")
    if connection is not None:
        return _write(target, publications, connection=connection, origin=origin) | {"mode": mode}
    try:
        return _write(target, publications) | {"mode": mode}
    except psycopg.Error as error:
        if not is_transient(error):
            raise
        return _write(target, publications) | {"mode": mode, "connection_retry": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for option in ("dry-run", "once", "status"):
        modes.add_argument("--" + option, dest="mode", action="store_const", const=option)
    args = parser.parse_args()
    try:
        target = environment_target("FREIGHTIQ_FORECAST_SYNC_URL")
        target.check_configuration()
        if args.mode == "once":
            report = manual_write(
                lambda: archive_connection(target, writer=True), read_forecast_publications,
                lambda publications, connection: synchronize_forecasts(target, publications, connection=connection),
            )
        else:
            report = synchronize_forecasts(target, read_forecast_publications(), mode=args.mode)
    except SyncBusy as error:
        print(json.dumps({"outcome": "busy", "lock_outcome": "busy", "error": str(error)}))
        return 2
    except psycopg.Error as error:
        parser.exit(1, f"Forecast archive stopped. Database error ({error.sqlstate or 'connection unavailable'}).\n")
    except (ValueError, OSError, KeyError, TypeError) as error:
        message = str(error) if isinstance(error, ValueError) else "Check the sealed forecast files and execution logs."
        parser.exit(1, f"Forecast archive stopped. {message}\n")
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
