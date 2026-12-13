"""Backfill, exact parity, incremental import and fault recovery on isolated fixtures."""

from datetime import date, datetime, timedelta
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

import pandas as pd
import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from FreightForcasting.simulated_live.automation.config import WORKSPACE, scheduled_time
from FreightForcasting.simulated_live.automation.pipeline import run_daily
from FreightForcasting.simulated_live.automation.storage import ROLLING_COLUMNS
from FreightForcasting.simulated_live.database import forecast_sync
from FreightForcasting.simulated_live.database.connection import ResearchTarget, ResearchTargetError
from FreightForcasting.simulated_live.database.forecast_ledger_reader import publication_bytes, read_forecast_publications
from FreightForcasting.simulated_live.database.forecast_sync import synchronize_forecasts
from FreightForcasting.simulated_live.database.ledger_reader import read_snapshot
from FreightForcasting.simulated_live.database.sync import SyncBusy, synchronize
from FreightForcasting.simulated_live.generate_extension import json_bytes
from FreightForcasting.simulated_live.provider import DAY, ROOT, object_sha, read_json

from test_forecast_schema import counts, empty_archive, fixture


class ForecastSyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = fixture()

    def setUp(self):
        empty_archive(self.fx.owner)

    def test_manual_cli_dry_run_backfill_and_replay(self):
        env = os.environ | {"FREIGHTIQ_FORECAST_SYNC_URL": self.fx.writer.url,
                            "FREIGHTIQ_CANONICAL_SYSTEM_ID": self.fx.writer.canonical_system_id}
        expected = 24 * len(self.fx.publications)
        for mode in ("dry-run", "once", "status", "once"):
            run = subprocess.run(
                [sys.executable, "-B", "-m", "FreightForcasting.simulated_live.database.forecast_sync", "--" + mode],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads(run.stdout)
            if mode == "dry-run":
                self.assertEqual((report["missing_rows"], counts(self.fx.owner)), (expected, (0, 0, 0)))
            elif mode == "once" and report["inserted_rows"]:
                self.assertEqual(report["inserted_rows"], expected)
            else:
                self.assertEqual(report["matched_rows"], expected)
            print("Archive CLI:", json.dumps(report), flush=True)
        self.assertEqual(counts(self.fx.owner), (expected, len(self.fx.publications), 0))

    def test_exact_source_and_numeric_round_trip_without_inference(self):
        with patch("FreightForcasting.simulated_live.inference.DateIndependentInference.__init__",
                   side_effect=AssertionError("Archive retrieval attempted inference.")):
            publications = read_forecast_publications()
            synchronize_forecasts(self.fx.writer, publications)
        with self.fx.owner.cursor(row_factory=dict_row) as cursor:
            for batch in publications:
                origin = batch.metadata["forecast_origin"]
                rows = cursor.execute("""
                    SELECT * FROM research.freight_forecasts WHERE forecast_origin = %s ORDER BY publication_index
                """, (origin,)).fetchall()
                self.assertEqual(len(rows), 24)
                for source, saved in zip(batch.rows, rows, strict=True):
                    self.assertTrue(forecast_sync._same(source, saved))
                    self.assertEqual(saved["row_sha256"], object_sha(saved["published_payload"]))
                payloads = [row["published_payload"] for row in rows]
                exports, seal, _ = publication_bytes(origin, payloads)
                root = WORKSPACE / "forecasts" / origin.isoformat()
                self.assertEqual(seal, (root / "publication.json").read_bytes())
                for name, content in exports.items():
                    self.assertEqual(content, (root / name).read_bytes())

    def test_conflicting_rows_and_duplicate_origins_fail_closed(self):
        synchronize_forecasts(self.fx.writer, self.fx.publications)
        first = self.fx.publications[0].rows[0]["forecast_id"]
        self.fx.owner.execute("UPDATE research.freight_forecasts SET q50 = q50 + 0.000000000001 WHERE forecast_id = %s",
                              (first,))
        with self.assertRaisesRegex(forecast_sync.ArchiveConflict, "Conflicting"):
            synchronize_forecasts(self.fx.writer, self.fx.publications)
        self.assertEqual(counts(self.fx.owner), (24 * len(self.fx.publications), len(self.fx.publications), 1))
        with self.assertRaisesRegex(forecast_sync.ArchiveConflict, "repeats"):
            synchronize_forecasts(self.fx.writer, (*self.fx.publications, self.fx.publications[0]))

    def test_corrupt_and_resealed_invalid_batches_are_rejected(self):
        for fault in ("corrupt_seal", "missing_scenario", "missing_horizon", "duplicate_id", "wrong_model", "wrong_calibration",
                      "unverified_snapshot"):
            with self.subTest(fault=fault), TemporaryDirectory() as scratch:
                workspace = copytree(WORKSPACE, Path(scratch) / "ledger")
                source = self.fx.publications[0].metadata["forecast_origin"].isoformat()
                external = workspace / "manifests" / "forecasts" / f"{source}.json"
                if fault == "corrupt_seal":
                    external.write_bytes(b"invalid seal")
                else:
                    seal = read_json(external)
                    rows = seal["publication"]["records"]
                    if fault == "missing_scenario":
                        rows.pop()
                    elif fault == "missing_horizon":
                        rows[1]["horizon_days"] = rows[0]["horizon_days"]
                        rows[1]["target_date"] = rows[0]["target_date"]
                    elif fault == "duplicate_id":
                        rows[1]["forecast_id"] = rows[0]["forecast_id"]
                    else:
                        field = {"wrong_model": "model_checksum", "wrong_calibration": "calibration_checksum",
                                 "unverified_snapshot": "input_snapshot_checksum"}[fault]
                        for row in rows:
                            row[field] = "0" * 64
                    files = {"forecasts.csv": pd.DataFrame.from_records(rows, columns=ROLLING_COLUMNS).to_csv(
                        index=False, lineterminator="\n").encode("utf-8"), "forecasts.json": json_bytes(rows)}
                    body = {"origin": source, "records": rows,
                            "files": {name: sha256(data).hexdigest() for name, data in files.items()}}
                    forged = json_bytes({"publication": body, "publication_sha256": object_sha(body)})
                    folder = workspace / "forecasts" / source
                    external.write_bytes(forged)
                    (folder / "publication.json").write_bytes(forged)
                    for name, data in files.items():
                        (folder / name).write_bytes(data)
                with self.assertRaises(ValueError):
                    read_forecast_publications(workspace)
        self.assertEqual(counts(self.fx.owner), (0, 0, 0))

    def test_failure_rolls_back_all_origins_and_records_separate_audit(self):
        insert = forecast_sync._insert
        last = self.fx.publications[-1].metadata["forecast_origin"]

        def fail_after_first_origin(connection, table, rows):
            if table == forecast_sync.ARCHIVE and rows[0]["forecast_origin"] == last:
                raise forecast_sync.ArchiveConflict("Injected archive write failure.")
            return insert(connection, table, rows)

        with patch.object(forecast_sync, "_insert", side_effect=fail_after_first_origin):
            with self.assertRaisesRegex(forecast_sync.ArchiveConflict, "Injected"):
                synchronize_forecasts(self.fx.writer, self.fx.publications)
        self.assertEqual(counts(self.fx.owner), (0, 0, 1))
        self.assertEqual(synchronize_forecasts(self.fx.writer, self.fx.publications)["inserted_rows"],
                         24 * len(self.fx.publications))

    def test_concurrent_write_lock_and_lost_commit_acknowledgement(self):
        with forecast_sync.archive_connection(self.fx.writer, writer=True) as holder, holder.transaction():
            forecast_sync._lock(holder)
            with self.assertRaises(SyncBusy):
                synchronize_forecasts(self.fx.writer, self.fx.publications)
        self.assertEqual(counts(self.fx.owner), (0, 0, 0))
        write = forecast_sync._write
        calls = 0

        def lost_ack(target, publications):
            nonlocal calls
            calls += 1
            result = write(target, publications)
            if calls == 1:
                raise psycopg.OperationalError("Injected lost commit acknowledgement.")
            return result

        with patch.object(forecast_sync, "_write", side_effect=lost_ack):
            result = synchronize_forecasts(self.fx.writer, self.fx.publications)
        self.assertTrue(result["connection_retry"])
        self.assertEqual((result["inserted_rows"], result["matched_rows"]), (0, 24 * len(self.fx.publications)))

    def test_rejects_wrong_cluster_canonical_port_reader_and_admin_for_archive(self):
        writer = self.fx.writer
        for target in (
            ResearchTarget(make_conninfo(writer.url, port=5432), writer.system_id, writer.canonical_system_id),
            ResearchTarget(writer.url, "1", writer.canonical_system_id), self.fx.reader, self.fx.admin,
        ):
            with self.assertRaises(ResearchTargetError):
                synchronize_forecasts(target, self.fx.publications)
        self.assertEqual(counts(self.fx.owner), (0, 0, 0))

    def test_later_fixture_adds_one_complete_publication_and_preserves_prefix(self):
        initial = self.fx.publications
        synchronize_forecasts(self.fx.writer, initial)
        next_origin = initial[-1].metadata["forecast_origin"] + DAY
        start = scheduled_time(next_origin)
        completed = start + timedelta(seconds=5)

        class FixtureClock(datetime):
            @classmethod
            def now(cls, tz=None):
                return (start + timedelta(seconds=3)).astimezone(tz)

        with TemporaryDirectory() as scratch:
            workspace = copytree(WORKSPACE, Path(scratch) / "ledger")
            with (patch("FreightForcasting.simulated_live.automation.pipeline.utc_now", side_effect=[start, completed]),
                  patch("FreightForcasting.simulated_live.inference.datetime", FixtureClock)):
                result = run_daily(workspace, trigger="scheduled")
            self.assertEqual((result["generated_observations"], result["forecast_rows"]), (12, 24))
            later = read_forecast_publications(workspace, now=completed)
            self.assertEqual(later[:-1], initial)
            with self.assertRaisesRegex(forecast_sync.ArchiveConflict, "Synchronize the exact"):
                synchronize_forecasts(self.fx.writer, later)
            synchronize(self.fx.base_sync, read_snapshot(workspace, now=completed), "once")
            report = synchronize_forecasts(self.fx.writer, later)
            self.assertEqual((report["inserted_rows"], report["matched_rows"]), (24, 24 * len(initial)))
            self.assertEqual(synchronize_forecasts(self.fx.writer, later)["inserted_rows"], 0)
            print("Incremental archive evidence:", next_origin, report, flush=True)
