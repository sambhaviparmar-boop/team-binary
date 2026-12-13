"""Verify the health contract using the sealed fixture and disposable PostgreSQL."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from psycopg.conninfo import make_conninfo

from FreightForcasting.simulated_live.automation.config import WORKSPACE
from FreightForcasting.simulated_live.database import sync, sync_worker
from FreightForcasting.simulated_live.database.connection import ResearchTarget
from FreightForcasting.simulated_live.database.forecast_ledger_reader import read_synchronization_snapshot
from FreightForcasting.simulated_live.database.sync_health import HealthThresholds, health_report
from FreightForcasting.simulated_live.database.sync_lock import SyncBusy, workflow_connection

from test_forecast_schema import fixture, verify_canonical


TABLES = (
    "freight_forecasts", "forecast_archive_runs", "synthetic_freight_observations",
    "pipeline_execution_logs", "ingestion_runs",
)


class SyncHealthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = fixture()
        cls.addClassCleanup(verify_canonical, cls.fx)
        cls.snapshot, cls.publications = read_synchronization_snapshot()
        cls.availability = min(batch.metadata["available_at"] for batch in cls.publications)
        cls.total_forecasts = sum(len(batch.rows) for batch in cls.publications)

    def setUp(self):
        self.fx.owner.execute("TRUNCATE " + ", ".join("research." + name for name in TABLES))

    def health(self, workspace=WORKSPACE, **options):
        return health_report(self.fx.base_sync, self.fx.writer, workspace, **options)

    def populate(self, workspace=WORKSPACE):
        report = sync_worker.run_worker(
            self.fx.base_sync, self.fx.writer, workspace, mode="once", worker_target=self.fx.worker,
            retry_policy=sync_worker.RetryPolicy(0),
        )
        self.assertEqual(report["outcome"], "synchronized", report)
        return report

    def counts(self):
        return self.fx.owner.execute(
            "SELECT " + ", ".join(f"(SELECT count(*) FROM research.{name})" for name in TABLES)
        ).fetchone()

    def ledger_copy(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        return shutil.copytree(WORKSPACE, Path(scratch.name) / "ledger")

    def test_healthy_synchronized_state(self):
        imported = self.populate()
        report = self.health()
        self.assertEqual((report["schema_version"], report["state"], report["database_connectivity"]),
                         (1, "HEALTHY", "available"), report)
        self.assertEqual(report["latest_available_observation_date"], report["latest_synchronized_observation_date"])
        self.assertEqual(report["latest_finalized_forecast_origin"], report["latest_archived_forecast_origin"])
        self.assertEqual(report["last_successful_synchronization"], imported["last_successful_synchronization"])
        self.assertEqual(report["latest_known_synchronization_outcome"]["outcome"], "success")
        self.assertEqual((report["missing_observation_count"], report["missing_forecast_count"]), (0, 0))
        self.assertFalse(report["unresolved_integrity_conflicts"])

    def test_empty_archive_and_missing_telemetry(self):
        report = self.health(now=self.availability)
        self.assertEqual((report["state"], report["reason"]), ("PENDING", "awaiting_archive"), report)
        self.assertEqual(report["missing_observation_count"], len(self.snapshot.observations))
        self.assertEqual(report["missing_forecast_count"], self.total_forecasts)
        self.assertEqual(report["oldest_pending_finalized_publication_age_seconds"], 0)
        self.assertEqual(report["latest_known_synchronization_outcome"],
                         {"outcome": "unknown", "at": None, "stage": None})
        self.assertIsNone(report["last_successful_synchronization"])
        self.assertIsNone(report["historical_retry_count"])
        self.assertIsNone(report["historical_lock_contention_count"])
        self.assertEqual(self.counts(), (0, 0, 0, 0, 0))

    def test_finalized_publication_awaiting_archive_and_exact_threshold(self):
        synchronize = sync.synchronize(self.fx.base_sync, self.snapshot, "once")
        self.assertFalse(synchronize["conflicts"])
        thresholds = HealthThresholds(archive_stale_minutes=17)
        boundary = self.availability + timedelta(minutes=17)
        before = self.health(thresholds=thresholds, now=boundary - timedelta(microseconds=1))
        at = self.health(thresholds=thresholds, now=boundary)
        self.assertEqual((before["state"], before["reason"]), ("PENDING", "awaiting_archive"))
        self.assertEqual((at["state"], at["reason"]), ("STALE", "archive_lag"))
        self.assertEqual(datetime.fromisoformat(at["oldest_pending_finalized_publication_available_at"]),
                         self.availability)
        self.assertEqual(at["oldest_pending_finalized_publication_age_seconds"], 17 * 60)
        self.assertEqual(at["missing_observation_count"], 0)
        self.assertEqual(at["missing_forecast_count"], self.total_forecasts)

    def test_last_success_staleness_threshold(self):
        archived = self.populate()
        last = datetime.fromisoformat(archived["last_successful_synchronization"])
        thresholds = HealthThresholds(sync_stale_minutes=5)
        recent = self.health(thresholds=thresholds, now=last + timedelta(seconds=299))
        stale = self.health(thresholds=thresholds, now=last + timedelta(minutes=5))
        self.assertEqual(recent["state"], "HEALTHY", recent)
        self.assertEqual((stale["state"], stale["reason"]), ("STALE", "last_success_too_old"))
        self.assertEqual(stale["seconds_since_last_successful_synchronization"], 300)
        self.assertIsNone(stale["oldest_pending_finalized_publication_age_seconds"])

    def test_unpublished_origin_is_distinct_from_archive_backlog(self):
        workspace = self.ledger_copy()
        origin = self.publications[-1].metadata["forecast_origin"].isoformat()
        (workspace / "manifests/forecasts" / f"{origin}.json").unlink()
        for record in (workspace / "logs").glob("*.json"):
            if any(event["origin"] == origin for event in json.loads(record.read_bytes())["forecasts"]):
                record.unlink()
        self.populate(workspace)
        report = self.health(workspace)
        self.assertEqual((report["state"], report["reason"]), ("PENDING", "awaiting_publication"), report)
        self.assertIn(origin, report["pending_publication_origins"])
        self.assertNotIn(origin, report["pending_archive_origins"])
        self.assertIsNone(report["oldest_pending_finalized_publication_available_at"])

    def test_active_worker_and_contention_without_failure_evidence(self):
        with workflow_connection(self.fx.worker.connect):
            with self.assertRaises(SyncBusy):
                sync.synchronize(self.fx.base_sync, self.snapshot, "once")
            observed = self.health(now=self.availability + timedelta(days=2))
        self.assertEqual((observed["state"], observed["reason"]), ("PENDING", "synchronization_running"))
        self.assertTrue(observed["workflow_lock_held"])
        self.assertIsNone(observed["historical_retry_count"])
        self.assertIsNone(observed["historical_lock_contention_count"])
        self.assertFalse(self.health(now=self.availability)["workflow_lock_held"])
        self.assertEqual(self.counts(), (0, 0, 0, 0, 0))

    def test_failed_audit_distinguishes_inactive_failure_and_active_recovery(self):
        batch = sync._batches(self.snapshot)[0]
        failure = sync._audit(batch, datetime.now(timezone.utc), error="PRIVATE_PAYLOAD_CANARY")
        sync._insert(self.fx.owner, sync.AUDITS, [failure])
        inactive = self.health()
        self.assertEqual((inactive["state"], inactive["reason"]), ("STALE", "synchronization_failed"))
        self.assertEqual(inactive["latest_known_synchronization_outcome"]["stage"], "ledger")
        self.assertEqual(inactive["latest_known_synchronization_outcome"]["outcome"], "failed")
        with workflow_connection(self.fx.worker.connect):
            recovering = self.health()
        self.assertEqual((recovering["state"], recovering["reason"]), ("RECOVERING", "running_after_failure"))
        self.assertNotIn("PRIVATE_PAYLOAD_CANARY", json.dumps(recovering))
        self.assertEqual(self.counts(), (0, 0, 0, 0, 1))
        self.populate()
        recovered = self.health()
        self.assertEqual(recovered["state"], "HEALTHY", recovered)

    def test_integrity_conflict_reports_identifiers_without_the_stored_payload(self):
        self.populate()
        record_id = self.snapshot.observations[0]["record_id"]
        self.fx.owner.execute("""
            UPDATE research.synthetic_freight_observations
            SET raw_payload = raw_payload || '{"canary": "PRIVATE_PAYLOAD_CANARY"}'::jsonb
            WHERE record_id = %s
        """, (record_id,))
        report = self.health()
        self.assertEqual((report["state"], report["reason"]), ("CONFLICT", "integrity_conflict"))
        self.assertIn(record_id, report["unresolved_integrity_conflicts"][0]["keys"])
        self.assertNotIn("PRIVATE_PAYLOAD_CANARY", json.dumps(report))
        self.assertEqual(report["database_connectivity"], "available")

    def test_unavailable_connection_returns_unknowns_without_credentials(self):
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))  # Keep the address reserved without opening a listening socket.
            port = unused.getsockname()[1]
            def unreachable(target):
                return ResearchTarget(make_conninfo(target.url, port=port, password="PRIVATE_DSN_CANARY"),
                                      target.system_id, target.canonical_system_id)
            report = health_report(unreachable(self.fx.base_sync), unreachable(self.fx.writer))
        self.assertEqual((report["state"], report["reason"], report["database_connectivity"]),
                         ("UNAVAILABLE", "database_unavailable", "unavailable"), report)
        self.assertIsNone(report["missing_observation_count"])
        self.assertIsNone(report["pending_archive_origins"])
        self.assertIsNone(report["workflow_lock_held"])
        self.assertNotIn("PRIVATE_DSN_CANARY", json.dumps(report))

    def test_health_uses_read_only_paths_and_preserves_audits(self):
        def audits():
            return tuple(self.fx.owner.execute(
                f"SELECT ingestion_run_id, completed_at FROM research.{table} ORDER BY ingestion_run_id"
            ).fetchall() for table in ("ingestion_runs", "forecast_archive_runs"))

        self.populate()
        before, fact_counts = audits(), self.counts()
        with patch.object(sync, "_write", side_effect=AssertionError("Health attempted ledger write")), \
             patch.object(sync_worker, "workflow_connection", side_effect=AssertionError("Health took ownership")), \
             patch("joblib.load", side_effect=AssertionError("Health tried to load a model")):
            report = self.health()
        self.assertEqual(report["state"], "HEALTHY", report)
        self.assertEqual((audits(), self.counts()), (before, fact_counts))
        self.assertNotIn("password", json.dumps(report))
