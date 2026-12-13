from datetime import date
import json
from pathlib import Path
from shutil import rmtree
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from FreightForcasting.simulated_live.automation.config import FROZEN_END, scheduled_time
from FreightForcasting.simulated_live.automation.observations import ObservationLedger, RollingV2Provider, build_generator
from FreightForcasting.simulated_live.automation.pipeline import pipeline_status, run_daily
from FreightForcasting.simulated_live.automation.storage import FORECAST_FILES, ForecastStorage
from FreightForcasting.simulated_live.csv_provider import HistoricalCSVProvider
from FreightForcasting.simulated_live.generate_extension import CHECKPOINT_NAME, atomic_publish, json_bytes, output_lock
from FreightForcasting.simulated_live.inference import DateIndependentInference
from FreightForcasting.simulated_live.provider import DAY, ROOT, file_sha, object_sha, read_json


FIRST = FROZEN_END + DAY
NEXT = FIRST + DAY


class ResearchStorageTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name)

    @unittest.skipUnless(sys.platform == "win32", "Windows ACL inheritance")
    def test_published_directories_and_payloads_inherit_windows_acl(self):
        # Start under ordinary inherited ACLs, as the rolling research workspace does.
        parent = (ROOT / "FreightForcasting" / "data").resolve()
        workspace = parent / f".acl-test-{uuid4().hex}"
        workspace.mkdir()
        self.assertEqual(workspace.resolve(), workspace)
        self.addCleanup(rmtree, workspace)
        (workspace / "state").mkdir()
        ledger = ObservationLedger(workspace)
        state, _ = ledger.ensure_current(build_generator(), FROZEN_END, scheduled_time(FIRST))
        provider = RollingV2Provider(HistoricalCSVProvider(), ledger, state)
        forecasts = DateIndependentInference().forecast_provider(provider, origin=FIRST, cutoff=FROZEN_END)
        storage = ForecastStorage(workspace)
        storage.publish(FIRST, forecasts, "acl-test", "SIMULATED_DAILY", True)
        folders = [ledger.directory(state), storage.batches / FIRST.isoformat()]
        published = [path for folder in folders for path in (folder, *folder.iterdir())]
        lookup = [*published]
        with TemporaryDirectory(prefix=".old-stage-", dir=workspace) as scratch:
            old_child = Path(scratch) / "batch"
            old_child.mkdir()
            old_publication = old_child.rename(workspace / "old-publication")
            if sys.version_info >= (3, 13):
                lookup.append(old_publication)
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", r"""
                    $ErrorActionPreference = 'Stop'
                    $paths = ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd())
                    $protected = foreach ($path in $paths) {
                        (Get-Acl -LiteralPath $path).AreAccessRulesProtected
                    }
                    ConvertTo-Json -InputObject @($protected) -Compress
                """], input=json.dumps([str(path) for path in lookup]), capture_output=True, text=True,
                check=True, timeout=25,
            )
        expected = [False] * len(published)
        if sys.version_info >= (3, 13):
            expected.append(True)
        self.assertEqual(json.loads(result.stdout), expected, dict(zip(lookup, expected)))
        for folder in folders:
            self.assertFalse(list(folder.parent.glob(".stage-*")))

    def test_missing_forecast_files_restore_original_bytes_without_rescoring(self):
        run_daily(self.workspace, as_of=FIRST)
        folder = self.workspace / "forecasts" / FIRST.isoformat()
        files = [folder / name for name in FORECAST_FILES]
        before = {p: p.read_bytes() for p in files}
        manifest = self.workspace / "manifests/forecasts" / f"{FIRST}.json"
        commit = manifest.read_bytes()
        for p in (*files, folder / "publication.json"):
            p.unlink()
        folder.rmdir()
        self.assertEqual(pipeline_status(self.workspace)["missing_forecast_origins"], [FIRST.isoformat()])
        with patch("FreightForcasting.simulated_live.automation.pipeline.DateIndependentInference",
                   side_effect=AssertionError("Historical execution metadata was discarded")):
            recovered = run_daily(self.workspace, as_of=FIRST)
        self.assertEqual(recovered["forecasts"][0]["action"], "recovered")
        self.assertEqual({p: p.read_bytes() for p in files}, before)
        self.assertEqual(manifest.read_bytes(), commit)

    def test_invalid_publication_fails_closed(self):
        run_daily(self.workspace, as_of=FIRST)
        manifest = self.workspace / "manifests/forecasts" / f"{FIRST}.json"
        manifest.write_text(manifest.read_text().replace("SIMULATED_DAILY", "MANUAL"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid forecast publication"):
            run_daily(self.workspace, as_of=FIRST)
        self.assertTrue(pipeline_status(self.workspace)["forecast_integrity_issues"])

    def test_repair_with_different_bytes_fails_even_with_a_valid_manifest_seal(self):
        run_daily(self.workspace, as_of=FIRST)
        manifest = self.workspace / "manifests/forecasts" / f"{FIRST}.json"
        seal = read_json(manifest)
        seal["publication"]["records"][0]["generated_at_utc"] = "2026-12-06T00:00:01Z"
        seal["publication_sha256"] = object_sha(seal["publication"])
        manifest.write_bytes(json_bytes(seal))
        folder = self.workspace / "forecasts" / FIRST.isoformat()
        (folder / "publication.json").write_bytes(json_bytes(seal))
        missing = folder / "forecasts.json"
        missing.unlink()
        with self.assertRaisesRegex(ValueError, "cannot reproduce committed bytes"):
            run_daily(self.workspace, as_of=FIRST)
        self.assertFalse(missing.exists())

    def test_total_loss_of_a_recorded_publication_is_not_rescored(self):
        run_daily(self.workspace, as_of=FIRST)
        folder = self.workspace / "forecasts" / FIRST.isoformat()
        for name in (*FORECAST_FILES, "publication.json"):
            (folder / name).unlink()
        folder.rmdir()
        (self.workspace / "manifests/forecasts" / f"{FIRST}.json").unlink()
        self.assertIn(FIRST.isoformat(), pipeline_status(self.workspace)["forecast_integrity_issues"])
        with self.assertRaisesRegex(ValueError, "Original publication manifest and forecast batch are missing"):
            run_daily(self.workspace, as_of=FIRST)
        self.assertFalse(folder.exists())

    def test_existing_conflicting_forecast_is_never_overwritten(self):
        run_daily(self.workspace, as_of=FIRST)
        path = self.workspace / "forecasts" / FIRST.isoformat() / "forecasts.csv"
        path.write_bytes(b"conflicting bytes\n")
        with self.assertRaisesRegex(ValueError, "Published forecast integrity mismatch"):
            run_daily(self.workspace, as_of=FIRST)
        self.assertEqual(path.read_bytes(), b"conflicting bytes\n")

    def test_missing_and_invalid_checkpoints_rebuild_exact_committed_state(self):
        run_daily(self.workspace, as_of=NEXT)
        ledger = ObservationLedger(self.workspace)
        expected = ledger.current()["hashes"]
        for missing in (True, False):
            with self.subTest(missing=missing):
                checkpoint = ledger.directory(ledger.current()) / CHECKPOINT_NAME
                if missing:
                    checkpoint.unlink()
                else:
                    checkpoint.write_bytes(b"invalid checkpoint")
                run = run_daily(self.workspace, as_of=NEXT)
                self.assertEqual(run["observation_state"], "recovered")
                self.assertEqual(ledger.current()["hashes"], expected)

    def test_generator_failure_preserves_commit_and_is_retried(self):
        run_daily(self.workspace, as_of=FIRST)
        ledger = ObservationLedger(self.workspace)
        before = ledger.current()
        with patch("FreightForcasting.simulated_live.automation.observations.generate_extension", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                run_daily(self.workspace, as_of=NEXT)
        self.assertEqual(ledger.current(), before)
        retry = run_daily(self.workspace, as_of=NEXT)
        self.assertEqual((retry["generated_observations"], retry["forecast_rows"]), (12, 24))
        self.assertIsNotNone(retry["retry_of"])

    def test_inference_failure_preserves_new_observations(self):
        run_daily(self.workspace, as_of=FIRST)
        with patch("FreightForcasting.simulated_live.automation.pipeline.DateIndependentInference",
                   side_effect=ValueError("Calibration verification failed")):
            with self.assertRaisesRegex(ValueError, "Calibration verification failed"):
                run_daily(self.workspace, as_of=NEXT)
        status = pipeline_status(self.workspace)
        self.assertEqual(status["latest_available_observation_date"], FIRST.isoformat())
        self.assertEqual(status["missing_forecast_origins"], [NEXT.isoformat()])
        retry = run_daily(self.workspace, as_of=NEXT)
        self.assertEqual((retry["generated_observations"], retry["forecast_rows"]), (0, 24))

    def test_observation_publication_pointer_is_unchanged_after_interruption(self):
        run_daily(self.workspace, as_of=FIRST)
        ledger = ObservationLedger(self.workspace)
        original = ledger.pointer.read_bytes()
        with patch("FreightForcasting.simulated_live.automation.observations.atomic_publish",
                   side_effect=OSError("publication interrupted")):
            with self.assertRaisesRegex(OSError, "publication interrupted"):
                run_daily(self.workspace, as_of=NEXT)
        self.assertEqual(ledger.pointer.read_bytes(), original)
        self.assertEqual(run_daily(self.workspace, as_of=NEXT)["generated_observations"], 12)

    def test_structural_rejection_does_not_publish_or_score(self):
        run_daily(self.workspace, as_of=FIRST)
        ledger = ObservationLedger(self.workspace)
        original = ledger.pointer.read_bytes()
        with patch("FreightForcasting.simulated_live.automation.observations.validate_observations",
                   side_effect=ValueError("incomplete date")):
            with self.assertRaisesRegex(ValueError, "incomplete date"):
                run_daily(self.workspace, as_of=NEXT)
        self.assertEqual(ledger.pointer.read_bytes(), original)
        self.assertFalse((self.workspace / "forecasts" / NEXT.isoformat()).exists())

    def test_forecast_interruption_before_manifest_is_unpublished_then_recovers(self):
        def interrupt(path, contents):
            if path.parent.name == "forecasts" and path.parent.parent.name == "manifests":
                raise OSError("interrupted before commit")
            atomic_publish(path, contents)

        with patch("FreightForcasting.simulated_live.automation.storage.atomic_publish", side_effect=interrupt):
            with self.assertRaisesRegex(OSError, "interrupted before commit"):
                run_daily(self.workspace, as_of=FIRST)
        self.assertEqual(pipeline_status(self.workspace)["published_forecast_rows"], 0)
        path = self.workspace / "forecasts" / FIRST.isoformat() / "forecasts.json"
        expected = file_sha(path)
        with patch("FreightForcasting.simulated_live.automation.pipeline.DateIndependentInference",
                   side_effect=AssertionError("Rescored an intact staged batch")):
            recovered = run_daily(self.workspace, as_of=FIRST)
        self.assertEqual(recovered["forecasts"][0]["action"], "recovered")
        self.assertEqual(file_sha(path), expected)
        self.assertEqual(pipeline_status(self.workspace)["published_forecast_rows"], 24)

    def test_cross_process_lock_blocks_a_second_cli_writer(self):
        state = self.workspace / "state"
        state.mkdir()
        with output_lock(state):
            result = subprocess.run([sys.executable, "-B", "-m", "FreightForcasting.simulated_live.automation.run_daily",
                                     "--workspace", str(self.workspace), "--as-of", str(FIRST)], cwd=ROOT,
                                    capture_output=True, text=True, timeout=25)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("holds the output lock", result.stderr)
        self.assertFalse((state / "current_observations.json").exists())
