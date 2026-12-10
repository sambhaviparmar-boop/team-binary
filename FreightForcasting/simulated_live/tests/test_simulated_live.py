"""Regression checks against checked-in inputs and the file-based ledger contract."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from FreightForcasting.simulated_live.generate_extension import (
    CHECKPOINT_NAME, CSV_NAME, MANIFEST_NAME, atomic_publish, csv_bytes, generate_extension,
    json_bytes, output_lock, read_observations,
)
from FreightForcasting.simulated_live.provider import (
    DAY, HERE, PROXIES, RATE, ROOT, completed_day, days_between, file_sha, object_sha, read_json,
)
from FreightForcasting.simulated_live.synthetic_provider import SyntheticProvider
from FreightForcasting.simulated_live.validate_extension import matched_end, validate_observations


START = date(2026, 1, 1)
END = date(2026, 1, 14)
REFERENCE = date(2026, 12, 5)
CLOCK = datetime(2026, 12, 6, 6, tzinfo=timezone.utc)
V2 = HERE / "specs" / "v2"
RELEASE = HERE.parent / "data" / "simulated_live" / "2026-12-05-v2"


class SyntheticLiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.provider = SyntheticProvider.from_repository(V2 / "simulation_config.json", V2 / "boundary_manifest.json")

    def setUp(self):
        self.provider.reset()
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def generate(self, end=END, name="ledger", **options):
        directory = self.root / name
        generate_extension(self.provider, directory, end, now=CLOCK, **options)
        return directory

    def same_output(self, left, right):
        for name in (CSV_NAME, CHECKPOINT_NAME, MANIFEST_NAME):
            self.assertEqual((left / name).read_bytes(), (right / name).read_bytes(), name)

    def rows(self, end=START):
        return [row for day in days_between(START, end) for row in self.provider.next_day(day).observations]

    def test_historical_boundary_initialization(self):
        self.assertEqual(self.provider.last_date, date(2025, 12, 31))
        self.assertEqual(self.provider.levels[:2], ("1511.900000", "1559.500000"))
        self.assertEqual(self.provider.boundary["historical_observations"], 21912)
        self.assertEqual(self.provider.boundary["historical_days"], 1826)
        actual = [float(value) for value in self.provider.levels[2:]]
        self.assertEqual(actual, [scenario["closing_rate_usd_dmt"] for scenario in self.provider.scenarios])

    def test_exact_scenario_registry(self):
        expected = {
            "AUS-HYD-HLD/Handymax/thermal_coal", "AUS-HYD-HLD/Supramax/thermal_coal",
            "AUS-HYD-PRD/Capesize/coking_coal", "AUS-HYD-PRD/Capesize/thermal_coal",
            "AUS-HYD-PRD/Panamax/coking_coal", "AUS-HYD-PRD/Panamax/thermal_coal",
            "AUS-HYD-PRD/Supramax/thermal_coal", "AUS-HYD-VIZ/Capesize/coking_coal",
            "AUS-HYD-VIZ/Capesize/thermal_coal", "AUS-HYD-VIZ/Panamax/coking_coal",
            "AUS-HYD-VIZ/Panamax/thermal_coal", "AUS-HYD-VIZ/Supramax/thermal_coal",
        }
        self.assertEqual({s["scenario_id"] for s in self.provider.scenarios}, expected)

    def test_complete_daily_observations_and_provenance(self):
        rows = self.rows(END)
        levels, _ = validate_observations(rows, self.provider, END)
        self.assertEqual(len(rows), 168)
        self.assertEqual(levels.shape, (14, 14))
        for row in rows:
            self.assertEqual(row["target_data_type"], "synthetic")
            self.assertEqual(row["rate_unit"], "USD/DMT")
            self.assertEqual((row["source_id"], row["lane_id"], row["imported_at"]), ("", "", ""))

    def test_record_ids_are_deterministic(self):
        rows = self.rows(END)
        self.assertEqual(rows[0]["record_id"], "FIQ-SIM-V2-AUS-HYD-HLD-Handymax-thermal_coal-20260101")
        self.assertEqual(len({row["record_id"] for row in rows}), len(rows))
        self.provider.reset()
        self.assertEqual(self.rows(END), rows)

    def test_seed_reproducibility(self):
        same = SyntheticProvider(self.provider.config, self.provider.boundary, self.provider.history)
        modified = {**self.provider.config, "master_seed": 43}
        other = SyntheticProvider(modified, {**self.provider.boundary, "config_sha256": object_sha(modified)}, self.provider.history)
        rows = self.rows()
        self.assertEqual(rows, list(same.next_day(START).observations))
        self.assertNotEqual(rows[0][RATE], other.next_day(START).observations[0][RATE])

    def test_daily_file_writes_match_single_range(self):
        full = self.generate(name="full")
        for day in days_between(START, END):
            daily = self.generate(day, "daily")
        self.same_output(full, daily)

    def test_all_reference_dates_match_daily_provider_and_frozen_csv(self):
        full = self.generate(REFERENCE, name="full")
        contents = (full / CSV_NAME).read_bytes()
        self.provider.reset()
        self.assertEqual(contents, csv_bytes(self.rows(REFERENCE)))
        self.assertEqual(len(read_observations(full / CSV_NAME)), 4068)
        self.same_output(full, RELEASE)

    def test_batch_generation_matches_single_range(self):
        full = self.generate(name="full")
        for offset in (3, 8, 13):
            batched = self.generate(START + timedelta(days=offset), "batched")
        self.same_output(full, batched)

    def test_interruption_recovers_csv_ahead_of_checkpoint(self):
        full = self.generate(name="full")
        initial = self.generate(START, "resumed")
        checkpoint = (initial / CHECKPOINT_NAME).read_bytes()

        def stop_after_csv(path, data):
            if path.name == CHECKPOINT_NAME:
                raise OSError("simulated interruption")
            atomic_publish(path, data)

        with patch("FreightForcasting.simulated_live.generate_extension.atomic_publish", side_effect=stop_after_csv):
            with self.assertRaisesRegex(OSError, "interruption"):
                self.generate(name="resumed")
        self.assertEqual((initial / CHECKPOINT_NAME).read_bytes(), checkpoint)
        self.assertEqual((initial / CSV_NAME).read_bytes(), (full / CSV_NAME).read_bytes())
        self.same_output(full, self.generate(name="resumed"))

    def test_missing_date_and_partial_date_backfill(self):
        full = self.generate(name="full")
        repaired = self.generate(name="repair")
        path = repaired / CSV_NAME
        rows = [row for row in read_observations(path) if row["assessment_date"] != "2026-01-05"]
        del rows[21]
        path.write_bytes(csv_bytes(rows))
        self.same_output(full, self.generate(name="repair", replay_from=START + 3 * DAY))

    def test_duplicate_keys_are_rejected(self):
        directory = self.generate(START)
        path = directory / CSV_NAME
        rows = read_observations(path)
        rows.append({**rows[0], "record_id": "FIQ-SIM-DUPLICATE"})
        path.write_bytes(csv_bytes(rows))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.generate()

    def test_invalid_scenario_is_rejected(self):
        rows = self.rows()
        rows[0]["vessel_class"] = "Capesize"
        with self.assertRaisesRegex(ValueError, "Unexpected scenario"):
            validate_observations(rows, self.provider, START)

    def test_invalid_checkpoint_fails_even_with_recomputed_seal(self):
        directory = self.generate(START)
        state_path = directory / CHECKPOINT_NAME
        doc = read_json(state_path)
        doc["state"]["levels"][0] = "987.000000"
        state_path.write_bytes(json_bytes({**doc, "state_sha256": object_sha(doc["state"])}))
        before = (directory / CSV_NAME).read_bytes()
        with self.assertRaisesRegex(ValueError, "Checkpoint state conflicts"):
            self.generate()
        self.assertEqual((directory / CSV_NAME).read_bytes(), before)
        state_path.write_bytes(json_bytes({"state": {"levels": []}, "state_sha256": "bad"}))
        with self.assertRaisesRegex(ValueError, "checkpoint checksum"):
            self.generate()

    def test_nonfinite_and_nonpositive_values_are_rejected(self):
        rows = self.rows()
        for field in (RATE, *PROXIES):
            original = rows[0][field]
            for bad in ("NaN", "inf", "-0.5", "0"):
                with self.subTest(field=field, bad=bad):
                    rows[0][field] = bad
                    with self.assertRaisesRegex(ValueError, "finite and positive"):
                        validate_observations(rows, self.provider, START)
            rows[0][field] = original

    def test_proxy_pairs_are_shared_and_inconsistency_is_rejected(self):
        rows = self.rows()
        self.assertEqual(len({tuple(row[key] for key in PROXIES) for row in rows}), 1)
        rows[-1][PROXIES[0]] = "2222.000000"
        with self.assertRaisesRegex(ValueError, "shared market inputs"):
            validate_observations(rows, self.provider, START)

    def test_historical_and_future_dates_are_rejected(self):
        for day in (START - DAY, REFERENCE + DAY):
            with self.assertRaisesRegex(ValueError, "Cutoff"):
                self.generate(day)
        with self.assertRaisesRegex(ValueError, "next assessment date"):
            self.provider.next_day(START + DAY)
        self.assertEqual(self.provider.next_day(START).assessment_date, START)
        self.assertEqual(matched_end(2025, date(2028, 2, 29)), date(2025, 2, 28))

    def test_kolkata_cutoff_at_midnight(self):
        before = datetime(2026, 12, 5, 18, 29, 59, tzinfo=timezone.utc)
        self.assertEqual(completed_day("Asia/Kolkata", before), date(2026, 12, 4))
        self.assertEqual(completed_day("Asia/Kolkata", before + timedelta(seconds=1)), REFERENCE)
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            completed_day("Asia/Kolkata", before.replace(tzinfo=None))

    def test_original_artifact_checksums(self):
        frozen = ROOT / "FreightForcasting/data/processed/models"
        artifacts = {
            **{ROOT / name: digest for name, digest in self.provider.config["historical_inputs"].items()},
            frozen / "quantile_models_capesize.joblib": "8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6",
            frozen / "quantile_models_capesize.interval_calibration.json": "8cb7db85b5031db9b6f68398bb19200e501fd4d50c9d597730a0f7e1565e1538",
        }
        for path, digest in artifacts.items():
            with self.subTest(path=path.name):
                self.assertEqual(file_sha(path), digest)

    def test_rerun_and_explicit_replay_preserve_bytes(self):
        first = self.generate(name="first")
        before = {name: (first / name).read_bytes() for name in (CSV_NAME, CHECKPOINT_NAME, MANIFEST_NAME)}
        self.generate(name="first", replay_from=START + 4 * DAY)
        self.generate(name="first")
        for name, contents in before.items():
            self.assertEqual((first / name).read_bytes(), contents)

    def test_conflicting_observations_are_not_overwritten(self):
        directory = self.generate(START)
        path = directory / CSV_NAME
        rows = read_observations(path)
        rows[0][RATE] = "99.500000"
        contents = csv_bytes(rows)
        path.write_bytes(contents)
        with self.assertRaisesRegex(ValueError, "conflicts with the committed prefix"):
            self.generate()
        self.assertEqual(path.read_bytes(), contents)

    def test_nonoverlapping_generation(self):
        directory = self.generate(START)
        with output_lock(directory), self.assertRaisesRegex(ValueError, "output lock"):
            self.generate()


if __name__ == "__main__":
    unittest.main()
