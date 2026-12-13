"""Sync tests use the real ledger read-only and write only to the verified disposable cluster."""

from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copytree
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from FreightForcasting.freight_data import _database_url
from FreightForcasting.simulated_live.automation.config import FROZEN_END, WORKSPACE, scheduled_time
from FreightForcasting.simulated_live.automation.observations import ObservationLedger
from FreightForcasting.simulated_live.automation.pipeline import run_daily
from FreightForcasting.simulated_live.database import ledger_reader, sync
from FreightForcasting.simulated_live.database.connection import ResearchTarget, ResearchTargetError
from FreightForcasting.simulated_live.generate_extension import (
    CHECKPOINT_NAME, CSV_NAME, MANIFEST_NAME, csv_bytes, json_bytes, last_levels, read_observations,
)
from FreightForcasting.simulated_live.provider import DAY, ROOT, file_sha, object_sha, read_json

from test_schema import MIGRATION, TEST_DATABASE, checked_endpoint, connect, historical_snapshot, identity


ORIGIN = FROZEN_END + DAY
MODE = "FreightForcasting.simulated_live.database.sync"


class ResearchSyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        admin_url = os.environ["FREIGHTIQ_RESEARCH_TEST_URL"]
        cluster = os.environ["FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID"]
        checked_endpoint(admin_url, database=TEST_DATABASE)
        canonical_url = _database_url()
        checked_endpoint(canonical_url, database="freightiq", port=5432)
        before = historical_snapshot(canonical_url)
        if before["research"] or before["forecast_storage"]:
            raise RuntimeError("Canonical schema no longer matches the Phase 4D.2 baseline.")
        cls.addClassCleanup(cls.verify_canonical, canonical_url, before)
        cls.owner = connect(admin_url)
        cls.addClassCleanup(cls.owner.close)
        if (identity(cls.owner) != (TEST_DATABASE, cluster) or cluster == before["cluster"]
                or cls.owner.execute("SELECT to_regclass('public.freight_observations')").fetchone()[0] is not None):
            raise RuntimeError("Isolated test cluster could not be verified.")

        cls.owner.execute("SET default_transaction_read_only = off")
        cls.password = uuid4().hex + uuid4().hex
        cls.role = "fiq_sync_" + uuid4().hex[:12]
        with cls.owner.transaction():
            cls.owner.execute(MIGRATION.read_text(encoding="utf-8"))
            cls.owner.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(cls.role), sql.Literal(cls.password)
            ))
            for grant in (
                "GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO {}",
                "GRANT USAGE ON SCHEMA research TO {}",
                "GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA research TO {}",
            ):
                cls.owner.execute(sql.SQL(grant).format(sql.Identifier(cls.role)))
        test_url = make_conninfo(admin_url, user=cls.role, password=cls.password)
        cls.target = ResearchTarget(test_url, cluster, before["cluster"])
        cls.env = os.environ | {"FREIGHTIQ_RESEARCH_SYNC_URL": test_url,
                               "FREIGHTIQ_CANONICAL_SYSTEM_ID": before["cluster"]}

        cls.actual = ledger_reader.read_snapshot()
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.fixture = cls.root / "fixture"
        run_daily(cls.fixture, as_of=ORIGIN)
        cls.base_path = copytree(cls.fixture, cls.root / "base")
        cls.base = cls.read(cls.base_path, ORIGIN)
        run_daily(cls.fixture, as_of=ORIGIN + DAY)
        cls.increment = cls.read(cls.fixture, ORIGIN + DAY)
        run_daily(cls.fixture, as_of=ORIGIN + 3 * DAY)
        cls.catchup = cls.read(cls.fixture, ORIGIN + 3 * DAY)

    @staticmethod
    def verify_canonical(url, before):
        after = historical_snapshot(url)
        print("Canonical after sync tests:", json.dumps(after), flush=True)
        if before != after:
            raise AssertionError("Canonical database changed during isolated synchronization tests.")

    @staticmethod
    def read(workspace, origin):
        return ledger_reader.read_snapshot(workspace, now=scheduled_time(origin))

    def setUp(self):
        self.owner.execute("""
            TRUNCATE research.synthetic_freight_observations, research.pipeline_execution_logs, research.ingestion_runs
        """)

    def sync(self, snapshot, mode="once"):
        return sync.synchronize(self.target, snapshot, mode)

    def inventory(self):
        return self.owner.execute("""
            SELECT (SELECT count(*) FROM research.synthetic_freight_observations),
                   (SELECT count(*) FROM research.pipeline_execution_logs),
                   (SELECT count(*) FROM research.ingestion_runs WHERE status = 'success'),
                   (SELECT count(*) FROM research.ingestion_runs WHERE status = 'failed')
        """).fetchone()

    def fresh_fixture(self, path=None):
        return copytree(path or self.fixture, self.root / uuid4().hex)

    def test_cli_dry_run_actual_backfill_status_and_identical_replay(self):
        def cli(mode):
            completed = subprocess.run([sys.executable, "-B", "-m", MODE, mode], cwd=ROOT, env=self.env,
                                       capture_output=True, text=True, timeout=45)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            return json.loads(completed.stdout)

        dry = cli("--dry-run")
        self.assertEqual(self.inventory(), (0, 0, 0, 0))
        initial = cli("--once")
        count = initial["inventories"]["observations"]["inserted_rows"]
        logs = initial["inventories"]["execution_logs"]["inserted_rows"]
        dry_count = dry["inventories"]["observations"]["missing_rows"]
        self.assertGreaterEqual(count, dry_count)
        for _ in range(3):
            status = cli("--status")
            replay = cli("--once")
            if all(v["inserted_rows"] == 0 for v in replay["inventories"].values()):
                break
        else:
            self.fail("Ledger kept advancing during the replay check.")
        self.assertEqual(status["inventories"]["observations"]["lag_days"], 0)
        self.assertEqual(replay["inventories"]["observations"]["inserted_rows"], 0)
        self.assertEqual(replay["inventories"]["execution_logs"]["inserted_rows"], 0)
        expected = replay["after"]
        obs_count, log_count, successful, failed = self.inventory()
        self.assertEqual((obs_count, log_count, failed),
                         (expected["observations"]["source_rows"], expected["execution_logs"]["source_rows"], 0))
        self.assertGreaterEqual(successful, 2)
        self.assertFalse(self.owner.execute("""
            SELECT EXISTS (SELECT 1 FROM pg_class WHERE relname IN ('freight_forecasts', 'forecast_distributions'))
        """).fetchone()[0])
        print("CLI evidence:", json.dumps({"dry_run_new": dry_count, "initial_inserted": count,
                                          "log_rows": logs, "observation_replay": 0, "log_replay": 0,
                                          "lag_days": 0}), flush=True)

    def test_exact_source_parity_and_original_execution_audit(self):
        self.sync(self.actual)
        with self.owner.cursor(row_factory=dict_row) as cursor:
            records = {r["record_id"]: r for r in cursor.execute(
                "SELECT * FROM research.synthetic_freight_observations"
            )}
            logs = {r["run_id"]: r for r in cursor.execute("SELECT * FROM research.pipeline_execution_logs")}
        for item in self.actual.observations:
            row = records[item["record_id"]]
            self.assertEqual({k: row[k] for k in item}, item)
            for key in ledger_reader.NUMERIC:
                self.assertEqual(row[key].as_tuple(), item[key].as_tuple())
        for item in self.actual.executions:
            row = logs[item["run_id"]]
            self.assertEqual({k: row[k] for k in item}, item)
        # The live ledger need not contain any particular historical failure.
        # Exact payload and identity parity above applies to every available run.
        self.assertEqual(set(logs), {item["run_id"] for item in self.actual.executions})
        self.assertEqual(self.owner.execute("""
            SELECT revision_id, source_digest FROM research.ingestion_runs WHERE batch_kind = 'observations'
        """).fetchone(), (self.actual.revision, self.actual.manifest_digest))

    def test_scheduled_failure_and_retry_records_round_trip_in_isolated_workspace(self):
        workspace = self.root / uuid4().hex
        run_daily(workspace, as_of=ORIGIN)
        with patch("FreightForcasting.automation.observations.generate_extension",
                   side_effect=PermissionError("injected disposable test failure")):
            with self.assertRaises(PermissionError):
                run_daily(workspace, as_of=ORIGIN + DAY, trigger="scheduled")
        run_daily(workspace, as_of=ORIGIN + DAY, trigger="scheduled")
        snapshot = self.read(workspace, ORIGIN + DAY)
        self.sync(snapshot)
        with self.owner.cursor(row_factory=dict_row) as cursor:
            logs = {r["run_id"]: r for r in cursor.execute("SELECT * FROM research.pipeline_execution_logs")}
        for item in snapshot.executions:
            self.assertEqual({key: logs[item["run_id"]][key] for key in item}, item)
        self.assertTrue(any(r["payload"].get("error", {}).get("type") == "PermissionError" for r in logs.values()))
        self.assertTrue(any(r["trigger"] == "scheduled" and r["status"] == "success" for r in logs.values()))
        self.assertTrue(any(r["retry_of"] for r in logs.values()))

    def test_increment_and_multiday_catchup(self):
        self.sync(self.base)
        first = self.sync(self.increment)
        self.assertEqual(first["inventories"]["observations"]["inserted_rows"], 12)
        self.assertEqual(first["inventories"]["execution_logs"]["inserted_rows"], 1)
        before = self.sync(self.catchup, "status")
        self.assertEqual(before["inventories"]["observations"]["lag_days"], 2)
        result = self.sync(self.catchup)
        self.assertEqual(result["inventories"]["observations"]["inserted_rows"], 24)
        self.assertEqual(result["after"]["observations"]["stored_rows"], len(self.base.observations) + 36)
        self.assertEqual(self.sync(self.catchup)["inventories"]["observations"]["inserted_rows"], 0)

    def test_conflicting_persisted_observation_with_original_digest_fails_closed(self):
        self.sync(self.base)
        self.owner.execute("""
            UPDATE research.synthetic_freight_observations
            SET raw_payload = jsonb_set(raw_payload, '{synthetic_market_shock}',
                CASE WHEN (raw_payload ->> 'synthetic_market_shock')::boolean THEN '1'::jsonb ELSE '0'::jsonb END)
            WHERE record_id = %s
        """, (self.base.observations[0]["record_id"],))
        status = self.sync(self.increment, "status")
        self.assertEqual(status["conflicts"][0]["count"], 1)
        with self.assertRaisesRegex(sync.SyncError, "conflict"):
            self.sync(self.increment)
        self.assertEqual(self.inventory(), (len(self.base.observations), len(self.base.executions), 2, 2))
        self.assertEqual(self.owner.execute("""
            SELECT jsonb_typeof(raw_payload -> 'synthetic_market_shock')
            FROM research.synthetic_freight_observations WHERE record_id = %s
        """, (self.base.observations[0]["record_id"],)).fetchone()[0], "number")

    def test_conflicting_existing_execution_fails_closed(self):
        self.sync(self.base)
        self.owner.execute("UPDATE research.pipeline_execution_logs SET forecast_rows = forecast_rows + 1")
        with self.assertRaisesRegex(sync.SyncError, "conflict"):
            self.sync(self.increment)
        self.assertEqual(self.inventory()[:2], (len(self.base.observations), len(self.base.executions)))

    def test_retry_evidence_preserves_interrupted_record_and_excludes_active_record(self):
        workspace = self.fresh_fixture(self.base_path)
        logs = workspace / "logs"
        original_path, = logs.glob("*.json")
        finalized = read_json(original_path)
        abandoned = uuid4().hex
        active = uuid4().hex
        running = dict(finalized, run_id=abandoned, status="running", forecasts=[], observations=[],
                       forecast_rows=0, generated_observations=0, validation_status="pending")
        del running["completed_at_utc"]
        (logs / (abandoned + ".json")).write_bytes(json_bytes(running))
        (logs / (active + ".json")).write_bytes(json_bytes(dict(running, run_id=active)))
        original_path.write_bytes(json_bytes(dict(finalized, retry_of=abandoned)))
        snapshot = self.read(workspace, ORIGIN)
        self.sync(snapshot)
        with self.owner.cursor(row_factory=dict_row) as cursor:
            records = {r["run_id"].hex: r for r in cursor.execute("SELECT * FROM research.pipeline_execution_logs")}
        self.assertNotIn(active, records)
        self.assertEqual(records[abandoned]["status"], "running")
        self.assertIsNone(records[abandoned]["completed_at"])
        self.assertEqual(records[finalized["run_id"]]["retry_of"].hex, abandoned)
        self.assertEqual(records[abandoned]["payload"], running)

    def test_resealed_invalid_batches_are_rejected_before_sql(self):
        for fault, expected in (("incomplete", "row count"), ("duplicate", "Duplicate"),
                                ("registry", "Unexpected scenario"), ("proxy", "Inconsistent shared"),
                                ("provenance", "Incorrect synthetic lineage")):
            with self.subTest(fault=fault):
                workspace = self.fresh_fixture()
                ledger = ObservationLedger(workspace)
                state = ledger.current()
                path = ledger.directory(state)
                rows = read_observations(path / CSV_NAME)
                if fault == "incomplete":
                    rows.pop()
                if fault == "duplicate":
                    rows[-1] = rows[-2].copy()
                if fault == "registry":
                    rows[-1]["route_id"] = "UNKNOWN"
                if fault == "proxy":
                    rows[-1]["bdi_proxy_value"] = rows[-1]["bpi_proxy_value"]
                if fault == "provenance":
                    payload = json.loads(rows[-1]["raw_payload"])
                    rows[-1]["raw_payload"] = json.dumps(dict(payload, generator_version="freightiq-sim-v1"))
                data = csv_bytes(rows)
                (path / CSV_NAME).write_bytes(data)
                manifest = read_json(path / MANIFEST_NAME)
                checkpoint = read_json(path / CHECKPOINT_NAME)["state"]
                checkpoint.update(csv_sha256=sha256(data).hexdigest(), levels=last_levels(rows, 12))
                (path / CHECKPOINT_NAME).write_bytes(json_bytes({"state": checkpoint, "state_sha256": object_sha(checkpoint)}))
                manifest.update(csv_sha256=checkpoint["csv_sha256"], checkpoint_sha256=file_sha(path / CHECKPOINT_NAME))
                (path / MANIFEST_NAME).write_bytes(json_bytes(manifest))
                state["hashes"] = {name: file_sha(path / name) for name in state["hashes"]}
                ledger.pointer.write_bytes(json_bytes(state))
                with self.assertRaisesRegex(ValueError, expected):
                    self.read(workspace, ORIGIN + 3 * DAY)
        self.assertEqual(self.inventory(), (0, 0, 0, 0))

    def test_corrupt_manifest_checkpoint_and_forecast_artifacts_are_rejected(self):
        for file in (MANIFEST_NAME, CHECKPOINT_NAME, CSV_NAME, "publication.json"):
            with self.subTest(file=file):
                workspace = self.fresh_fixture()
                ledger = ObservationLedger(workspace)
                target = (workspace / "forecasts" / ORIGIN.isoformat() / file if file == "publication.json"
                          else ledger.directory(ledger.current()) / file)
                target.write_bytes(b"broken fixture")
                with self.assertRaises(ValueError):
                    self.read(workspace, ORIGIN + 3 * DAY)
        self.assertEqual(self.inventory(), (0, 0, 0, 0))

    def test_retries_when_observation_pointer_changes_during_capture(self):
        workspace = self.fresh_fixture(self.base_path)
        watch = ledger_reader._watch
        captured = False

        def rotate(ledger, forecasts):
            nonlocal captured
            value = watch(ledger, forecasts)
            if not captured:
                captured = True
                run_daily(workspace, as_of=ORIGIN + DAY)
            return value

        with patch.object(ledger_reader, "_watch", side_effect=rotate):
            result = self.read(workspace, ORIGIN + DAY)
        self.assertEqual(len(result.observations), len(self.base.observations) + 12)

    def test_transaction_failure_rolls_back_facts_and_success_audits(self):
        insert = sync._insert

        def fail(connection, table, rows):
            if table == sync.EXECUTIONS:
                raise sync.SyncError("Injected execution insert failure.")
            return insert(connection, table, rows)

        with patch.object(sync, "_insert", side_effect=fail), self.assertRaisesRegex(sync.SyncError, "Injected"):
            self.sync(self.base)
        self.assertEqual(self.inventory(), (0, 0, 0, 2))
        self.sync(self.base)
        self.assertEqual(self.inventory(), (len(self.base.observations), len(self.base.executions), 2, 2))

    def test_concurrent_writer_is_refused_without_partial_rows_or_audits(self):
        with self.target.connect() as holder, holder.transaction():
            sync._lock(holder)
            with self.assertRaisesRegex(sync.SyncBusy, "in progress"):
                self.sync(self.base)
        self.assertEqual(self.inventory(), (0, 0, 0, 0))

    def test_uncertain_commit_retries_and_recognizes_previous_commit(self):
        write = sync._write
        calls = 0

        def lost_ack(target, snapshot):
            nonlocal calls
            calls += 1
            result = write(target, snapshot)
            if calls == 1:
                raise psycopg.OperationalError("Injected lost commit acknowledgement.")
            return result

        with patch.object(sync, "_write", side_effect=lost_ack):
            result = self.sync(self.base)
        self.assertTrue(result["connection_retry"])
        self.assertEqual(result["inventories"]["observations"]["inserted_rows"], 0)
        self.assertEqual(self.inventory(), (len(self.base.observations), len(self.base.executions), 2, 0))

    def test_rejects_canonical_ports_clusters_and_admin_role(self):
        for target in (
            ResearchTarget("", self.target.system_id, self.target.canonical_system_id),
            ResearchTarget(make_conninfo(self.target.url, port=5432), self.target.system_id, self.target.canonical_system_id),
            ResearchTarget(self.target.url, self.target.canonical_system_id, self.target.canonical_system_id),
            ResearchTarget(self.target.url, "1", self.target.canonical_system_id),
            ResearchTarget(os.environ["FREIGHTIQ_RESEARCH_TEST_URL"], self.target.system_id, self.target.canonical_system_id),
        ):
            with self.assertRaises(ResearchTargetError), target.connect():
                self.fail("Unsafe write target was admitted.")
        self.assertEqual(self.inventory(), (0, 0, 0, 0))
