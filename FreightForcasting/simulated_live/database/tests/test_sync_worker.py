"""Use the verified ledger and disposable append-only roles to exercise the worker."""

from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from psycopg.rows import dict_row

from FreightForcasting.simulated_live.automation.config import WORKSPACE
from FreightForcasting.simulated_live.database import ledger_reader, sync_worker
from FreightForcasting.simulated_live.database.connection import ResearchTarget
from FreightForcasting.simulated_live.database.forecast_ledger_reader import read_synchronization_snapshot
from FreightForcasting.simulated_live.database.sync import SyncError, _same

from test_forecast_schema import fixture, verify_canonical


TABLES = (
    "freight_forecasts", "forecast_archive_runs", "synthetic_freight_observations",
    "pipeline_execution_logs", "ingestion_runs",
)


class ResearchSyncWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = fixture()
        cls.addClassCleanup(verify_canonical, cls.fx)
        cls.snapshot, cls.publications = read_synchronization_snapshot()

    def setUp(self):
        self.fx.owner.execute("TRUNCATE " + ", ".join("research." + name for name in TABLES))

    def run_mode(self, mode, workspace=WORKSPACE, **targets):
        return sync_worker.run_worker(
            targets.get("research_target", self.fx.base_sync),
            targets.get("forecast_target", self.fx.writer),
            workspace, mode=mode, worker_target=targets.get("worker_target", self.fx.worker),
        )

    def counts(self):
        return self.fx.owner.execute(
            "SELECT " + ", ".join(f"(SELECT count(*) FROM research.{name})" for name in TABLES)
        ).fetchone()

    def local_workspace(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        return shutil.copytree(WORKSPACE, Path(scratch.name) / "ledger")

    def pending_publication(self, workspace):
        """Hold the last external seal and its finalizing logs outside the read view."""
        origin = self.publications[-1].metadata["forecast_origin"].isoformat()
        sealed = workspace / "manifests/forecasts" / f"{origin}.json"
        files = {sealed: sealed.read_bytes()}
        for log in (workspace / "logs").glob("*.json"):
            payload = json.loads(log.read_bytes())
            if any(event["origin"] == origin for event in payload["forecasts"]):
                files[log] = log.read_bytes()
        self.assertGreater(len(files), 1)
        for path in files:
            path.unlink()
        return origin, files

    def test_empty_dry_run_and_status_write_no_records(self):
        for mode in ("dry-run", "status"):
            with self.subTest(mode=mode):
                report = self.run_mode(mode)
                self.assertEqual(report["outcome"], "pending", report)
                self.assertEqual(report["missing_observation_count"], len(self.snapshot.observations))
                self.assertEqual(report["missing_execution_record_count"], len(self.snapshot.executions))
                self.assertEqual(report["missing_forecast_count"], sum(len(p.rows) for p in self.publications))
                self.assertEqual(report["pending_execution_origins"], report["pending_archive_origins"])
                self.assertIsNone(report["last_successful_synchronization"])
                self.assertEqual(self.counts(), (0, 0, 0, 0, 0))

    def test_initial_sync_and_exact_read_back_parity(self):
        result = self.run_mode("once")
        self.assertEqual(result["outcome"], "synchronized", result)
        self.assertEqual(result["inserted"], {
            "observations": len(self.snapshot.observations), "execution_logs": len(self.snapshot.executions),
            "forecasts": sum(len(p.rows) for p in self.publications),
        })
        expected_rows = {
            "synthetic_freight_observations": ("record_id", self.snapshot.observations),
            "pipeline_execution_logs": ("run_id", self.snapshot.executions),
            "freight_forecasts": ("forecast_id", [row for item in self.publications for row in item.rows]),
        }
        with self.fx.owner.cursor(row_factory=dict_row) as cursor:
            for table, (key, records) in expected_rows.items():
                rows = {row[key]: row for row in cursor.execute(f"SELECT * FROM research.{table}")}
                self.assertEqual(set(rows), {row[key] for row in records})
                self.assertTrue(all(_same(row, rows[row[key]]) for row in records), table)
        self.assertEqual(result["latest_verified_observation_date"], result["latest_committed_observation_date"])
        self.assertEqual(result["latest_finalized_forecast_origin"], result["latest_archived_forecast_origin"])
        self.assertFalse(result["pending_archive_origins"])
        self.assertIsNotNone(result["last_successful_synchronization"])
        print("Worker initial synchronization:", json.dumps(result, sort_keys=True), flush=True)

    def test_identical_replay_preserves_successful_audit_ids(self):
        initial = self.run_mode("once")
        self.assertEqual(initial["outcome"], "synchronized", initial)
        def audits():
            return tuple(self.fx.owner.execute(
                f"SELECT ingestion_run_id FROM research.{table} ORDER BY ingestion_run_id"
            ).fetchall() for table in ("ingestion_runs", "forecast_archive_runs"))
        before = audits()
        replay = self.run_mode("once")
        self.assertEqual(replay["outcome"], "up_to_date", replay)
        self.assertEqual(replay["inserted"], dict.fromkeys(initial["inserted"], 0))
        self.assertEqual(audits(), before)
        self.assertEqual(replay["last_successful_synchronization"], initial["last_successful_synchronization"])
        print("Worker identical replay:", json.dumps(replay, sort_keys=True), flush=True)

    def test_unsealed_is_excluded_until_finalized_then_new_batch_is_imported(self):
        workspace = self.local_workspace()
        origin, files = self.pending_publication(workspace)
        self.assertTrue((workspace / "forecasts" / origin / "publication.json").is_file())
        first = self.run_mode("once", workspace)
        self.assertEqual(first["outcome"], "synchronized", first)
        self.assertIn(origin, first["pending_publication_origins"])
        self.assertNotIn(origin, first["pending_archive_origins"])
        for path, content in files.items():
            path.write_bytes(content)
        status = self.run_mode("status", workspace)
        self.assertIn(origin, status["pending_archive_origins"])
        self.assertNotIn(origin, status["pending_publication_origins"])
        second = self.run_mode("once", workspace)
        # A single execution can finalize several origins; restoring that record
        # makes every pending batch from the execution eligible, not just the last.
        expected = sum(len(p.rows) for p in self.publications
                       if p.metadata["forecast_origin"].isoformat() in first["pending_publication_origins"])
        self.assertGreaterEqual(expected, len(self.publications[-1].rows))
        self.assertEqual(second["inserted"]["forecasts"], expected, second)
        self.assertEqual(second["inserted"]["observations"], 0)
        self.assertEqual(second["latest_archived_forecast_origin"], origin)

    def test_sealed_files_without_finalize_event_are_pending(self):
        workspace = self.local_workspace()
        origin, files = self.pending_publication(workspace)
        seal = workspace / "manifests/forecasts" / f"{origin}.json"
        seal.write_bytes(files[seal])
        report = self.run_mode("dry-run", workspace)
        self.assertIn(origin, report["pending_publication_origins"], report)
        self.assertNotIn(origin, report["pending_archive_origins"])
        self.assertEqual(self.counts(), (0, 0, 0, 0, 0))

    def test_corrupt_finalized_artifacts_report_exact_origin_before_writes(self):
        origin = self.publications[-1].metadata["forecast_origin"].isoformat()
        for relative in (f"manifests/forecasts/{origin}.json", f"forecasts/{origin}/forecasts.csv",
                         f"forecasts/{origin}/forecasts.json", f"forecasts/{origin}/publication.json"):
            with self.subTest(relative=relative):
                workspace = self.local_workspace()
                (workspace / relative).write_bytes(b"corrupted fixture")
                report = self.run_mode("once", workspace)
                self.assertEqual(report["outcome"], "integrity_conflict", report)
                self.assertEqual(report["integrity_conflicts"], [{"origin": origin, "artifact": relative}])
                self.assertEqual(self.counts(), (0, 0, 0, 0, 0))

    def test_source_advancement_retries_snapshot_as_one_unit(self):
        workspace = self.local_workspace()
        _, files = self.pending_publication(workspace)
        source_observations = ledger_reader._observations
        reads = 0
        def advance(*args):
            nonlocal reads
            result = source_observations(*args)
            reads += 1
            if reads == 1:
                for path, content in files.items():
                    path.write_bytes(content)
            return result
        with patch.object(ledger_reader, "_observations", side_effect=advance):
            report = self.run_mode("once", workspace)
        self.assertEqual(reads, 2)
        self.assertEqual(report["outcome"], "synchronized", report)
        self.assertEqual(report["inserted"]["forecasts"], sum(len(p.rows) for p in self.publications))

    def test_observation_sync_failure_prevents_archive(self):
        with patch.object(sync_worker, "synchronize", side_effect=SyncError("Injected sync error")), \
             patch.object(sync_worker, "synchronize_forecasts") as archive:
            report = self.run_mode("once")
        archive.assert_not_called()
        self.assertEqual(report["outcome"], "integrity_conflict")
        self.assertEqual(report["stage"], "observation_and_execution_sync")
        self.assertEqual(self.counts(), (0, 0, 0, 0, 0))

    def test_archive_rejects_missing_committed_execution_evidence(self):
        def false_confirmation(target, snapshot, mode, **kwargs):
            inventories = {
                key: {"stored_through": snapshot.manifest["last_observation_date"], "missing_rows": 0}
                for key in ("observations", "execution_logs")
            }
            return {"after": inventories, "inventories": inventories, "conflicts": []}
        with patch.object(sync_worker, "synchronize", side_effect=false_confirmation):
            report = self.run_mode("once")
        self.assertEqual(report["outcome"], "integrity_conflict", report)
        self.assertIn("execution logs", report["integrity_conflicts"][0]["issue"])
        self.assertEqual(self.counts()[:1], (0,))

    def test_database_conflicting_values_fail_without_overwrite(self):
        initial = self.run_mode("once")
        self.assertEqual(initial["outcome"], "synchronized", initial)
        self.fx.owner.execute("""
            UPDATE research.synthetic_freight_observations
            SET freight_rate_usd_per_tonne = freight_rate_usd_per_tonne + 1 WHERE record_id = %s
        """, (self.snapshot.observations[0]["record_id"],))
        before = self.counts()
        preview = self.run_mode("status")
        self.assertEqual(preview["outcome"], "integrity_conflict", preview)
        report = self.run_mode("once")
        self.assertEqual(report["outcome"], "integrity_conflict", report)
        self.assertEqual(report["inserted"]["forecasts"], 0)
        self.assertEqual(self.counts()[:-1], before[:-1])
        failed_audits = self.fx.owner.execute("""
            SELECT batch_kind, rows_inserted, rows_matched, error_code FROM research.ingestion_runs
            WHERE status = 'failed' ORDER BY batch_kind
        """).fetchall()
        self.assertEqual(failed_audits, [
            ("execution_logs", 0, 0, "SyncError"), ("observations", 0, 0, "SyncError"),
        ])
        row = self.snapshot.observations[0]
        stored = self.fx.owner.execute("""
            SELECT freight_rate_usd_per_tonne FROM research.synthetic_freight_observations WHERE record_id = %s
        """, (row["record_id"],)).fetchone()[0]
        self.assertEqual(stored, row["freight_rate_usd_per_tonne"] + 1)

    def test_rejects_canonical_and_unapproved_roles_before_writing(self):
        canonical = ResearchTarget(self.fx.canonical_url, self.fx.admin.system_id, self.fx.admin.canonical_system_id)
        for overrides in (
            {"research_target": canonical}, {"forecast_target": self.fx.reader},
            {"research_target": self.fx.admin},
        ):
            with self.subTest(target=tuple(overrides)):
                report = self.run_mode("once", **overrides)
                self.assertEqual(report["outcome"], "failed", report)
                self.assertIsNone(report["research_database"])
                self.assertEqual(self.counts(), (0, 0, 0, 0, 0))

    def test_worker_loads_no_model_and_never_modifies_its_ledger(self):
        workspace = self.local_workspace()
        def fingerprint():
            return {path.relative_to(workspace): sha256(path.read_bytes()).hexdigest()
                    for path in workspace.rglob("*") if path.is_file()}
        before = fingerprint()
        with ExitStack() as stack:
            for path in ("joblib.load", "lightgbm.Booster.predict",
                         "FreightForcasting.forecast_inference.ForecastInference.__init__",
                         "FreightForcasting.simulated_live.inference.DateIndependentInference.__init__"):
                stack.enter_context(patch(path, side_effect=AssertionError("Worker reached a model path")))
            report = self.run_mode("once", workspace)
        self.assertEqual(report["outcome"], "synchronized", report)
        self.assertEqual(fingerprint(), before)
