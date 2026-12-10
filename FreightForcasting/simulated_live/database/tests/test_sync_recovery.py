"""Exercise workflow ownership and recovery against real disposable PostgreSQL sessions."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
import sys
from threading import Event, current_thread
import unittest
from unittest.mock import patch

import psycopg

from FreightForcasting.simulated_live.database import forecast_sync, sync, sync_worker
from FreightForcasting.simulated_live.database.forecast_ledger_reader import read_synchronization_snapshot
from FreightForcasting.simulated_live.database.sync_lock import SyncBusy, WORKFLOW_LOCK, workflow_connection

from test_forecast_schema import fixture, verify_canonical


POLICY = sync_worker.RetryPolicy(1, 0, 0)
NO_RETRY = sync_worker.RetryPolicy(0, 0, 0)


class SyncRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = fixture()
        cls.addClassCleanup(verify_canonical, cls.fx)
        cls.snapshot, cls.publications = read_synchronization_snapshot()

    def setUp(self):
        self.fx.owner.execute("""
            TRUNCATE research.freight_forecasts, research.forecast_archive_runs,
                     research.synthetic_freight_observations, research.pipeline_execution_logs,
                     research.ingestion_runs
        """)

    def run_once(self, policy=POLICY, **kwargs):
        return sync_worker.run_worker(
            self.fx.base_sync, self.fx.writer, worker_target=self.fx.worker,
            mode=kwargs.pop("mode", "once"), retry_policy=policy, **kwargs,
        )

    def facts(self):
        return self.fx.owner.execute("""
            SELECT (SELECT count(*) FROM research.synthetic_freight_observations),
                   (SELECT count(*) FROM research.pipeline_execution_logs),
                   (SELECT count(*) FROM research.freight_forecasts)
        """).fetchone()

    def audits(self):
        return tuple(self.fx.owner.execute(
            f"SELECT ingestion_run_id, completed_at FROM research.{table} WHERE status='success' ORDER BY 1"
        ).fetchall() for table in ("ingestion_runs", "forecast_archive_runs"))

    def assert_complete(self, report):
        self.assertIn(report["outcome"], {"synchronized", "up_to_date"}, report)
        self.assertFalse(report["pending_stages"], report)
        self.assertEqual(report["lock_outcome"], "released")
        self.assertEqual(self.facts(), (len(self.snapshot.observations), len(self.snapshot.executions),
                                       sum(len(batch.rows) for batch in self.publications)))

    def test_competing_workers_and_manual_commands_while_status_is_available(self):
        entered, resume = Event(), Event()
        original = sync_worker.read_synchronization_snapshot

        def pause(*args, **kwargs):
            if current_thread().name.startswith("workflow-holder"):
                entered.set()
                if not resume.wait(30):
                    raise AssertionError("No competitor released the fixture.")
            return original(*args, **kwargs)

        with patch.object(sync_worker, "read_synchronization_snapshot", side_effect=pause):
            with ThreadPoolExecutor(1, thread_name_prefix="workflow-holder") as pool:
                active = pool.submit(self.run_once)
                try:
                    self.assertTrue(entered.wait(15))
                    competing = self.run_once()
                    self.assertEqual((competing["outcome"], competing["lock_outcome"],
                                      competing["retry_count"]), ("busy", "busy", 0))
                    for module, url, variable in (
                        ("sync", self.fx.base_sync.url, "FREIGHTIQ_RESEARCH_SYNC_URL"),
                        ("forecast_sync", self.fx.writer.url, "FREIGHTIQ_FORECAST_SYNC_URL"),
                    ):
                        env = os.environ | {variable: url, "FREIGHTIQ_CANONICAL_SYSTEM_ID": self.fx.canonical["cluster"]}
                        cli = subprocess.run([
                            sys.executable, "-B", "-m", f"FreightForcasting.simulated_live.database.{module}", "--once",
                        ], env=env, text=True, capture_output=True, timeout=25)
                        self.assertEqual(cli.returncode, 2, cli.stderr)
                        self.assertEqual(json.loads(cli.stdout)["outcome"], "busy")
                    self.assertEqual(self.run_once(mode="status")["outcome"], "pending")
                    self.assertEqual(self.run_once(mode="dry-run")["outcome"], "pending")
                    self.assertEqual(self.facts(), (0, 0, 0))
                    print("Workflow contention: second worker and both manual CLIs busy; read-only modes available.",
                          flush=True)
                finally:
                    resume.set()
                self.assert_complete(active.result(timeout=30))
        with workflow_connection(self.fx.worker.connect):
            pass  # Successful completion released the prior session's lock.

    def test_success_and_exception_release_workflow_lock(self):
        with patch.object(sync_worker, "read_synchronization_snapshot", side_effect=ValueError("Invalid source")):
            result = self.run_once()
        self.assertEqual((result["outcome"], result["lock_outcome"]), ("failed", "released"))
        with workflow_connection(self.fx.base_sync.connect):
            pass
        self.assert_complete(self.run_once())

    def test_forced_worker_process_termination_releases_lock(self):
        script = """
import json, time
from FreightForcasting.simulated_live.database import sync_worker
def pause(*args, **kwargs):
    print("holding workflow lock", flush=True)
    time.sleep(45)
sync_worker.read_synchronization_snapshot = pause
sync_worker.main(["--once"])
"""
        env = os.environ | {
            "FREIGHTIQ_RESEARCH_SYNC_URL": self.fx.base_sync.url,
            "FREIGHTIQ_FORECAST_SYNC_URL": self.fx.writer.url,
            "FREIGHTIQ_RESEARCH_WORKER_URL": self.fx.worker.url,
            "FREIGHTIQ_CANONICAL_SYSTEM_ID": self.fx.canonical["cluster"],
        }
        with subprocess.Popen([sys.executable, "-B", "-u", "-c", script],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
            try:
                with ThreadPoolExecutor(1) as pool:
                    line = pool.submit(proc.stdout.readline)
                    try:
                        self.assertEqual(line.result(timeout=15).strip(), "holding workflow lock")
                        self.assertEqual(self.run_once()["outcome"], "busy")
                    finally:
                        proc.kill()
            finally:
                proc.communicate(timeout=15)
        # A bounded wait uses real lock contention because Windows may deliver socket EOF asynchronously.
        from time import monotonic, sleep
        end = monotonic() + 5
        while True:
            try:
                with workflow_connection(self.fx.worker.connect):
                    break
            except SyncBusy:
                if monotonic() >= end:
                    raise
                sleep(0.05)
        self.assertEqual(self.facts(), (0, 0, 0))
        print("Forced process termination: workflow lock reacquired; no facts committed.", flush=True)

    def test_lock_session_loss_blocks_stale_write_even_after_successor_acquires(self):
        old = sync_worker.read_synchronization_snapshot

        def lose(*args, **kwargs):
            pid = self.fx.owner.execute("""
                SELECT pid FROM pg_locks WHERE locktype='advisory' AND classid=%s AND objid=%s
                  AND objsubid=2 AND granted
            """, WORKFLOW_LOCK).fetchone()[0]
            self.assertTrue(self.fx.owner.execute("SELECT pg_terminate_backend(%s, 5000)", (pid,)).fetchone()[0])
            with workflow_connection(self.fx.worker.connect):
                stale = old(*args, **kwargs)
                self.assertEqual(self.facts(), (0, 0, 0))
                return stale

        with patch.object(sync_worker, "read_synchronization_snapshot", side_effect=lose):
            report = self.run_once(NO_RETRY)
        self.assertEqual((report["outcome"], report["lock_outcome"]), ("retry_exhausted", "lost"), report)
        self.assertEqual(self.facts(), (0, 0, 0))
        self.assert_complete(self.run_once())

    def test_unlocked_session_cannot_write_through_either_synchronizer(self):
        from FreightForcasting.simulated_live.database.sync_lock import OwnershipLost
        with self.fx.worker.connect() as connection:
            with self.assertRaises(OwnershipLost):
                sync.synchronize(self.fx.base_sync, self.snapshot, "once", connection=connection)
            with self.assertRaises(OwnershipLost):
                forecast_sync.synchronize_forecasts(self.fx.writer, self.publications, connection=connection)
        self.assertEqual(self.facts(), (0, 0, 0))

    def test_temporary_connection_failure_and_bounded_exhaustion(self):
        real = sync_worker._targets
        with patch.object(sync_worker, "_targets", side_effect=[psycopg.OperationalError("temp"),
                                                               real(self.fx.base_sync, self.fx.writer, self.fx.worker)]):
            result = self.run_once()
        self.assert_complete(result)
        self.assertEqual((result["retry_count"], result["recovery_outcome"]), (1, "snapshot_reconciled"))
        with patch.object(sync_worker, "_targets", side_effect=psycopg.OperationalError("temp")) as call:
            result = self.run_once(sync_worker.RetryPolicy(2, 0, 0))
        self.assertEqual((result["outcome"], result["retry_count"], call.call_count), ("retry_exhausted", 2, 3))

    def test_coordinator_requires_union_of_approved_permissions_without_retry(self):
        report = sync_worker.run_worker(self.fx.base_sync, self.fx.writer, mode="once",
                                        worker_target=self.fx.base_sync, retry_policy=POLICY)
        self.assertEqual((report["outcome"], report["error_classification"], report["retry_count"]),
                         ("failed", "target_rejected", 0), report)
        self.assertEqual(self.facts(), (0, 0, 0))
        with workflow_connection(self.fx.worker.connect):
            pass

    def test_serialization_failure_retries_and_integrity_failure_does_not(self):
        insert = sync._insert
        injected = False

        def serialize(connection, table, rows):
            nonlocal injected
            if not injected and table == sync.OBSERVATIONS:
                injected = True
                raise psycopg.errors.SerializationFailure("Injected concurrent transaction abort")
            return insert(connection, table, rows)
        with patch.object(sync, "_insert", side_effect=serialize):
            self.assert_complete(report := self.run_once())
        self.assertEqual(report["retry_count"], 1)
        before = self.audits()
        self.fx.owner.execute("""
            UPDATE research.synthetic_freight_observations SET freight_rate_usd_per_tonne=freight_rate_usd_per_tonne+1
            WHERE record_id=%s
        """, (self.snapshot.observations[0]["record_id"],))
        conflict = self.run_once()
        self.assertEqual((conflict["outcome"], conflict["retry_count"]), ("integrity_conflict", 0), conflict)
        self.assertEqual(self.audits(), before)

    def test_interrupted_observation_transaction_rolls_back_and_replays(self):
        insert = sync._insert
        def interrupted(connection, table, rows):
            insert(connection, table, rows)
            if table == sync.OBSERVATIONS:
                pid = connection.execute("SELECT pg_backend_pid()").fetchone()[0]
                self.fx.owner.execute("SELECT pg_terminate_backend(%s, 5000)", (pid,))
                connection.execute("SELECT 1")
        with patch.object(sync, "_insert", side_effect=interrupted):
            result = self.run_once(NO_RETRY)
        self.assertEqual(result["outcome"], "retry_exhausted", result)
        self.assertEqual(self.facts(), (0, 0, 0))
        self.assertEqual(self.audits(), ([], []))
        self.assert_complete(self.run_once())

    def test_restart_between_stages_preserves_ledger_audits(self):
        with patch.object(sync_worker, "synchronize_forecasts", side_effect=psycopg.ProgrammingError("stop")):
            report = self.run_once()
        self.assertEqual(report["outcome"], "partially_synchronized", report)
        saved, _ = self.audits()
        self.assertTrue(saved)
        self.assertEqual(self.facts()[2], 0)
        result = self.run_once()
        self.assert_complete(result)
        self.assertEqual(result["inserted"]["observations"], 0)
        self.assertEqual(self.audits()[0], saved)
        self.assertEqual(result["recovery_outcome"], "resumed_archive")

    def test_interrupted_forecast_transaction_leaves_valid_prefix(self):
        original = forecast_sync._insert
        second = self.publications[1].metadata["forecast_origin"]

        def interrupted(connection, table, rows):
            original(connection, table, rows)
            if table == forecast_sync.ARCHIVE and rows[0]["forecast_origin"] == second:
                pid = connection.execute("SELECT pg_backend_pid()").fetchone()[0]
                self.fx.owner.execute("SELECT pg_terminate_backend(%s, 5000)", (pid,))
                connection.execute("SELECT 1")

        with patch.object(forecast_sync, "_insert", side_effect=interrupted):
            report = self.run_once(NO_RETRY)
        self.assertEqual(report["outcome"], "retry_exhausted", report)
        self.assertEqual(self.facts()[2], len(self.publications[0].rows))
        saved, archived = self.audits()
        self.assertEqual(len(archived), 1)
        self.assert_complete(self.run_once())
        self.assertEqual(self.audits()[0], saved)
        self.assertIn(archived[0], self.audits()[1])

    def test_lost_observation_commit_ack_reconciles_without_rewriting(self):
        write = sync._write_on_connection
        saved = None

        def lost(connection, snapshot):
            nonlocal saved
            result = write(connection, snapshot)
            saved = self.audits()[0]
            connection.close()
            raise psycopg.OperationalError("Injected lost observation commit acknowledgement")

        with patch.object(sync, "_write_on_connection", side_effect=lost) as call, patch.object(
            sync_worker, "read_synchronization_snapshot", wraps=read_synchronization_snapshot,
        ) as capture:
            report = self.run_once()
        self.assert_complete(report)
        self.assertEqual((report["retry_count"], call.call_count, capture.call_count), (1, 1, 1))
        self.assertEqual(self.audits()[0], saved)
        self.assertEqual(report["matched"]["observations"], len(self.snapshot.observations))
        print("Lost observation acknowledgement:", json.dumps({key: report[key] for key in (
            "retry_count", "lock_losses", "matched", "inserted", "recovery_outcome",
        )}, sort_keys=True), flush=True)

    def test_lost_forecast_commit_ack_reconciles_and_resumes_missing_origins(self):
        write = forecast_sync._write_on_connection
        saved = None
        written = []

        def lost(connection, publications, origin):
            nonlocal saved
            self.assertNotIn(origin, written)
            written.append(origin)
            result = write(connection, publications, origin)
            if len(written) == 1:
                saved = self.audits()[1][0]
                connection.close()
                raise psycopg.OperationalError("Injected lost forecast commit acknowledgement")
            return result

        with patch.object(forecast_sync, "_write_on_connection", side_effect=lost):
            report = self.run_once()
        self.assert_complete(report)
        self.assertEqual((report["retry_count"], len(written)), (1, len(self.publications)))
        self.assertIn(saved, self.audits()[1])
        self.assertEqual(report["matched"]["forecasts"], len(self.publications[0].rows))
        print("Lost forecast acknowledgement:", json.dumps({key: report[key] for key in (
            "retry_count", "lock_losses", "matched", "inserted", "recovery_outcome",
        )}, sort_keys=True), flush=True)

    def test_after_all_commits_before_reporting_retries_verification_only(self):
        archive = sync_worker.synchronize_forecasts
        injected = False

        def lose(target, publications, **kwargs):
            nonlocal injected
            result = archive(target, publications, **kwargs)
            if kwargs.get("mode") == "status" and not result["missing_rows"] and not injected:
                injected = True
                kwargs["connection"].close()
                raise psycopg.OperationalError("Report connection lost")
            return result

        with patch.object(sync_worker, "synchronize_forecasts", side_effect=lose):
            self.assert_complete(report := self.run_once())
        self.assertEqual(report["retry_count"], 1)
        saved = self.audits()
        self.assertEqual(self.run_once()["outcome"], "up_to_date")
        self.assertEqual(self.audits(), saved)
