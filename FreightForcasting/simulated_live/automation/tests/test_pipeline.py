from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

from FreightForcasting.simulated_live.automation.config import FROZEN, FROZEN_END, FROZEN_HASHES, LOCAL_ZONE, WORKSPACE
from FreightForcasting.simulated_live.automation.observations import ObservationLedger, RollingV2Provider
from FreightForcasting.simulated_live.automation.pipeline import pipeline_status, run_daily
from FreightForcasting.simulated_live.csv_provider import HistoricalCSVProvider
from FreightForcasting.simulated_live.forecast_contract import FORECAST_COLUMNS, RESEARCH_ONLY, require_operational_approval
from FreightForcasting.simulated_live.generate_extension import CSV_NAME, read_observations
from FreightForcasting.simulated_live.inference import DateIndependentInference
from FreightForcasting.simulated_live.provider import DAY, HERE, PROXIES, RATE, ROOT, completed_day, file_sha, read_json


FIRST = FROZEN_END + DAY


class DailyPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.workspace = Path(scratch.name)
        cls.baseline = run_daily(cls.workspace, as_of=FIRST)
        ledger = ObservationLedger(cls.workspace)
        cls.seed_hashes = ledger.current()["hashes"]
        cls.catchup = run_daily(cls.workspace, as_of=date(2026, 12, 9))

    def frame(self, origin):
        return pd.DataFrame(read_json(self.workspace / "forecasts" / origin / "forecasts.json"))

    def test_frozen_seed_and_baseline(self):
        self.assertEqual(self.seed_hashes, FROZEN_HASHES)
        self.assertEqual((self.baseline["generated_observations"], self.baseline["forecast_rows"]), (0, 24))
        actual = self.frame("2026-12-06")
        self.assertEqual(set(actual["target_date"]), {"2027-01-05", "2027-02-04"})
        phase4a = HERE.parent / "data/simulated_live/phase_4a/forecasts"
        expected = pd.DataFrame(read_json(phase4a / "research_only_unapproved_simulation_2026-12-06_asof_2026-12-05.json"))
        columns = ["scenario_id", "horizon_days", "target_date", "q10", "q50", "q90", "input_snapshot_checksum"]
        pd.testing.assert_frame_equal(actual[columns], expected[columns], check_exact=True)

    def test_incremental_days_extend_exact_prefix_and_share_proxies(self):
        ledger = ObservationLedger(self.workspace)
        path = ledger.directory(ledger.current()) / CSV_NAME
        self.assertTrue(path.read_bytes().startswith((FROZEN / CSV_NAME).read_bytes()))
        rows = read_observations(path)[4068:]
        self.assertEqual(len(rows), 36)
        keys = {(row["assessment_date"], row["route_id"], row["vessel_class"], row["commodity"]) for row in rows}
        self.assertEqual(len(keys), 36)
        for day in ("2026-12-06", "2026-12-07", "2026-12-08"):
            daily = [r for r in rows if r["assessment_date"] == day]
            self.assertEqual(len(daily), 12)
            self.assertEqual(sum(r["vessel_class"] == "Capesize" for r in daily), 4)
            self.assertEqual(len({tuple(r[name] for name in PROXIES) for r in daily}), 1)
            self.assertTrue(all(float(row[RATE]) > 0 and row["target_data_type"] == "synthetic" for row in daily))

    def test_catch_up_lookback_and_targets(self):
        ledger = ObservationLedger(self.workspace)
        provider = RollingV2Provider(HistoricalCSVProvider(), ledger, ledger.current())
        for origin, dates in ((date(2026, 12, 7), {"2027-01-06", "2027-02-05"}),
                              (date(2026, 12, 8), {"2027-01-07", "2027-02-06"})):
            window = provider.read_observations(origin - 30 * DAY, origin - DAY).observations
            self.assertEqual(len(window), 360)
            self.assertEqual(window.assessment_date.min().date(), origin - 30 * DAY)
            self.assertEqual(window.assessment_date.max().date(), origin - DAY)
            frame = self.frame(origin.isoformat())
            self.assertEqual(len(frame), 24)
            self.assertEqual(set(frame.target_date), dates)
        self.assertEqual([r["execution_kind"] for r in self.catchup["forecasts"]],
                         ["RETROSPECTIVE_CATCH_UP", "RETROSPECTIVE_CATCH_UP", "SIMULATED_DAILY"])
        status = pipeline_status(self.workspace)
        self.assertEqual(status["published_forecast_rows"], 96)
        self.assertEqual(status["latest_available_observation_date"], "2026-12-08")
        self.assertEqual(status["missing_observation_dates"], [])
        self.assertEqual(status["missing_forecast_origins"], [])

    def test_replay_preserves_forecast_files_and_timestamps(self):
        published = list((self.workspace / "forecasts").glob("*/*"))
        before = {p: (file_sha(p), p.stat().st_mtime_ns) for p in published}
        with patch("FreightForcasting.simulated_live.automation.pipeline.DateIndependentInference",
                   side_effect=AssertionError("An existing forecast was scored again")):
            replay = run_daily(self.workspace, as_of=date(2026, 12, 9))
        self.assertEqual((replay["generated_observations"], replay["forecast_rows"]), (0, 0))
        self.assertEqual(before, {p: (file_sha(p), p.stat().st_mtime_ns) for p in published})

    def test_future_perturbation_and_research_admission(self):
        ledger = ObservationLedger(self.workspace)
        provider = RollingV2Provider(HistoricalCSVProvider(), ledger, ledger.current())
        engine = DateIndependentInference()
        kwargs = {"origin": "2026-12-07", "cutoff": "2026-12-06"}
        before = engine.forecast_provider(provider, **kwargs)
        provider._extension.loc[provider._extension.assessment_date.ge("2026-12-07"), [RATE, *PROXIES]] = "invalid"
        after = engine.forecast_provider(provider, **kwargs)
        pd.testing.assert_frame_equal(before.drop(columns="generated_at_utc"), after.drop(columns="generated_at_utc"))
        published = self.frame("2026-12-07").loc[:, list(FORECAST_COLUMNS)]
        self.assertTrue(published.forecast_status.eq(RESEARCH_ONLY).all())
        with self.assertRaisesRegex(ValueError, "no operational approval"):
            require_operational_approval(published)

    def test_kolkata_completed_day_and_explicit_workspace_guard(self):
        before = datetime(2026, 12, 6, 18, 29, tzinfo=timezone.utc)
        after = datetime(2026, 12, 6, 18, 30, tzinfo=timezone.utc)
        self.assertEqual(completed_day(LOCAL_ZONE.key, before), date(2026, 12, 5))
        self.assertEqual(completed_day(LOCAL_ZONE.key, after), date(2026, 12, 6))
        with self.assertRaisesRegex(ValueError, "isolated workspace"):
            run_daily(WORKSPACE, as_of=FIRST)

    def test_all_92_protected_hashes_match(self):
        phase4a = read_json(HERE.parent / "data/simulated_live/phase_4a/integrity.json")
        expected = {p: record["after"] for p, record in phase4a["protected_file_sha256"].items()}
        expected.update(phase4a["phase_4a_file_sha256"])
        self.assertEqual(len(expected), 92)
        self.assertEqual({p: file_sha(ROOT / p) for p in expected}, expected)
