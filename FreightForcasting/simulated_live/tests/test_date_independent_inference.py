"""Offline Phase 4A inference and backward compatibility checks."""

from datetime import date
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH, MODEL_PATH, ForecastInference
from FreightForcasting.freight_data import load_research_observations
from FreightForcasting.freight_features import FEATURE_COLUMNS
from FreightForcasting.simulated_live.csv_provider import HistoricalCSVProvider, ResearchCSVProvider
from FreightForcasting.simulated_live.forecast_contract import (
    FORECAST_COLUMNS, HISTORICAL_REPLAY, RESEARCH_ONLY, DataSource, require_operational_approval,
    validate_offline_output,
)
from FreightForcasting.simulated_live.inference import (
    CALIBRATION_SHA, LOOKBACK_DAYS, MODEL_OBSERVATIONS, MODEL_SHA, DateIndependentInference,
    feature_input, validate_window,
)
from FreightForcasting.simulated_live.provider import HERE, PROXIES, RATE, ROOT, file_sha, read_json
from FreightForcasting.simulated_live.run_inference import export_forecasts


ORIGIN = "2026-01-01"
CUTOFF = "2025-12-31"
CALIBRATION_PATH = CAPESIZE_MODEL_PATH.with_suffix(".interval_calibration.json")


class DateIndependentInferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = HistoricalCSVProvider()
        cls.research = ResearchCSVProvider(cls.history)
        cls.service = DateIndependentInference()
        cls.old = ForecastInference(CAPESIZE_MODEL_PATH)
        cls.legacy_history = load_research_observations()
        cls.window = cls.history.read_observations(date(2025, 12, 2), date(2025, 12, 31)).observations

    def direct(self, frame, origin=ORIGIN, cutoff=CUTOFF, source=DataSource.OFFLINE):
        return self.service.forecast(frame, origin=origin, cutoff=cutoff, data_source_classification=source,
                                     data_provider_version="dataframe-test-v1")

    def test_historical_prediction_parity_is_exact(self):
        origin = "2025-09-01"
        expected = self.old.predict_history(self.legacy_history, origin)
        result = self.service.forecast_provider(self.history, origin=origin, cutoff="2025-08-31")
        np.testing.assert_array_equal(
            result[["route_id", "vessel_class", "commodity", "horizon_days"]],
            expected[["route_id", "vessel_class", "commodity", "horizon"]],
        )
        np.testing.assert_array_equal(result[["q10", "q50", "q90"]], expected[["q10_cal", "q50_pred", "q90_cal"]])
        self.assertTrue(result["forecast_status"].eq(HISTORICAL_REPLAY).all())

    def test_boundary_uses_only_december_data(self):
        result = self.direct(self.window, source=DataSource.HISTORICAL)
        self.assertEqual(result.groupby("horizon_days")["target_date"].first().to_dict(), {30: "2026-01-31", 60: "2026-03-02"})
        self.assertEqual(len(result), 24)

    def test_arbitrary_leap_year_origin_from_dataframe(self):
        shifted = self.window.loc[:, list(MODEL_OBSERVATIONS)].copy()
        shifted["assessment_date"] += pd.Timestamp("2032-03-01") - pd.Timestamp(ORIGIN)
        result = self.direct(shifted, origin="2032-03-01", cutoff="2032-02-29")
        self.assertEqual(set(result["target_date"]), {"2032-03-31", "2032-04-30"})
        self.assertEqual(result["scenario_id"].nunique(), 12)

    def test_provider_is_asked_for_exact_lookback(self):
        with patch.object(self.research, "read_observations", wraps=self.research.read_observations) as read:
            self.service.forecast_provider(self.research, origin="2026-12-06", cutoff="2026-12-05")
        read.assert_called_once_with(date(2026, 11, 6), date(2026, 12, 5))
        self.assertEqual(LOOKBACK_DAYS, 30)

    def test_insufficient_history(self):
        with self.assertRaisesRegex(ValueError, "Insufficient history"):
            self.direct(self.window[self.window["assessment_date"] > pd.Timestamp("2025-12-02")])

    def test_early_and_future_cutoffs_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Insufficient history at this cutoff"):
            self.direct(self.window, cutoff="2025-12-30")
        with self.assertRaisesRegex(ValueError, "must precede"):
            self.direct(self.window, cutoff=ORIGIN)

    def test_missing_internal_date(self):
        frame = self.window[self.window["assessment_date"] != pd.Timestamp("2025-12-12")]
        with self.assertRaisesRegex(ValueError, "missing date: 2025-12-12"):
            self.direct(frame)

    def test_incomplete_assessment_date_string_is_rejected(self):
        frame = self.window.copy()
        frame["assessment_date"] = frame["assessment_date"].dt.strftime("%Y-%m-%d")
        frame.loc[frame.index[0], "assessment_date"] = "2025-12"
        with self.assertRaisesRegex(ValueError, "full ISO calendar dates"):
            self.direct(frame)

    def test_missing_scenario(self):
        with self.assertRaisesRegex(ValueError, "Missing scenario"):
            self.direct(self.window.iloc[1:])

    def test_invalid_scenario_combination(self):
        frame = self.window.copy()
        frame.loc[frame.index[0], "route_id"] = "AUS-HYD-VIZ"
        self.assertEqual(frame.iloc[0]["vessel_class"], "Handymax")
        with self.assertRaisesRegex(ValueError, "Invalid scenario key"):
            self.direct(frame)

    def test_duplicate_observations(self):
        with self.assertRaisesRegex(ValueError, "Duplicate scenario-date"):
            self.direct(pd.concat([self.window, self.window.iloc[:1]], ignore_index=True))

    def test_invalid_rates_proxies_and_units(self):
        for field, value in ((RATE, "0"), (RATE, True), (PROXIES[0], "nan"), (PROXIES[1], "inf"), ("rate_unit", "USD/MT")):
            with self.subTest(field=field, value=value):
                frame = self.window.copy()
                frame.loc[frame.index[0], field] = value
                with self.assertRaisesRegex(ValueError, "finite and positive|rate_unit disagrees"):
                    self.direct(frame)

    def test_proxies_must_agree_across_scenarios(self):
        frame = self.window.copy()
        frame.loc[frame.index[0], PROXIES[0]] = "99999"
        with self.assertRaisesRegex(ValueError, "must be shared"):
            self.direct(frame)

    def test_origin_and_future_perturbations_do_not_leak(self):
        origin = "2026-06-01"
        frame = self.research.read_observations(date(2026, 4, 1), date(2026, 7, 1)).observations
        future = frame["assessment_date"] >= pd.Timestamp(origin)
        self.assertTrue(frame["assessment_date"].eq(pd.Timestamp(origin)).any())
        first = self.direct(frame, origin=origin, cutoff="2026-05-31")
        altered = frame.copy()
        altered.loc[future, [RATE, *PROXIES, "route_id", "record_id"]] = "not valid input"
        second = self.direct(altered, origin=origin, cutoff="2026-05-31")
        pd.testing.assert_frame_equal(first.drop(columns="generated_at_utc"), second.drop(columns="generated_at_utc"), check_exact=True)

    def test_feature_only_origin_rows(self):
        origin = pd.Timestamp(ORIGIN)
        normalized = validate_window(self.window, pd.Timestamp("2025-12-02"), pd.Timestamp(CUTOFF), self.history.scenario_registry())
        combined = feature_input(normalized, origin)
        rows = combined.loc[combined["assessment_date"].eq(origin)]
        self.assertEqual((len(combined), len(rows)), (372, 12))
        self.assertTrue(rows.loc[:, [RATE, *PROXIES]].isna().all().all())
        self.assertEqual(combined.loc[combined["assessment_date"].lt(origin), RATE].notna().sum(), 360)

    def test_exact_feature_order_and_categorical_levels(self):
        with patch.object(self.service._model, "predict", wraps=self.service._model.predict) as predict:
            self.direct(self.window)
        features = predict.call_args.args[0]
        self.assertEqual(tuple(features.columns), FEATURE_COLUMNS)
        categories = read_json(HERE.parent / "data" / "processed" / "capesize_evaluation" / "training_manifest.json")["categories"]
        for name, expected in categories.items():
            self.assertEqual(features[name].cat.categories.tolist(), expected)

    def test_explicit_frozen_model_selection(self):
        result = self.direct(self.window)
        self.assertTrue(result["model_checksum"].eq(MODEL_SHA).all())
        self.assertTrue(result["calibration_checksum"].eq(CALIBRATION_SHA).all())
        with patch("FreightForcasting.forecast_inference.joblib.load") as load:
            with self.assertRaisesRegex(ValueError, "quantile_models.joblib"):
                DateIndependentInference(MODEL_PATH)
            load.assert_not_called()

    def test_missing_calibration_rejected_before_deserialization(self):
        with TemporaryDirectory() as folder:
            copy = Path(folder) / CAPESIZE_MODEL_PATH.name
            shutil.copyfile(CAPESIZE_MODEL_PATH, copy)
            with patch("FreightForcasting.forecast_inference.joblib.load") as load:
                with self.assertRaisesRegex(ValueError, "Required inference artifact is missing.*interval_calibration"):
                    DateIndependentInference(copy)
                load.assert_not_called()

    def test_incorrect_calibration_checksum_rejected(self):
        with TemporaryDirectory() as folder:
            copy = Path(folder) / CAPESIZE_MODEL_PATH.name
            shutil.copyfile(CAPESIZE_MODEL_PATH, copy)
            copy.with_suffix(".interval_calibration.json").write_bytes(CALIBRATION_PATH.read_bytes() + b"\n")
            with patch("FreightForcasting.forecast_inference.joblib.load") as load:
                with self.assertRaisesRegex(ValueError, "checksum mismatch.*interval_calibration"):
                    DateIndependentInference(copy)
                load.assert_not_called()

    def test_research_output_dates_counts_and_quantile_order(self):
        with patch("psycopg.connect", side_effect=AssertionError("Unexpected database call")):
            result = self.service.forecast_provider(self.research, origin="2026-12-06", cutoff="2026-12-05")
        self.assertEqual(tuple(result.columns), FORECAST_COLUMNS)
        self.assertEqual(result.groupby("target_date").size().to_dict(), {"2027-01-05": 12, "2027-02-04": 12})
        self.assertEqual(result["forecast_id"].nunique(), 24)
        self.assertEqual(result["scenario_id"].nunique(), 12)
        self.assertTrue(np.isfinite(result[["q10", "q50", "q90"]]).all().all())
        self.assertTrue(((result["q10"] > 0) & (result["q10"] <= result["q50"]) & (result["q50"] <= result["q90"])).all())
        self.assertEqual(result["raw_quantile_crossing"].dtype, bool)

    def test_research_status_cannot_silently_enter_operations(self):
        research = self.service.forecast_provider(self.research, origin=ORIGIN, cutoff=CUTOFF)
        self.assertTrue(research["forecast_status"].eq(RESEARCH_ONLY).all())
        self.assertTrue(research["data_source_classification"].eq(DataSource.FROZEN_V2).all())
        with self.assertRaisesRegex(ValueError, "no operational approval"):
            require_operational_approval(research)
        with self.assertRaisesRegex(ValueError, "does not authorize"):
            validate_offline_output(research.assign(forecast_status=HISTORICAL_REPLAY))
        with self.assertRaisesRegex(ValueError, "registered CSV provider"):
            validate_offline_output(research.assign(forecast_status=HISTORICAL_REPLAY, data_source_classification=DataSource.HISTORICAL))

    def test_v2_cannot_be_relabelled_as_pinned_history(self):
        frame = self.research.read_observations(date(2026, 1, 1), date(2026, 1, 30)).observations
        with self.assertRaisesRegex(ValueError, "pinned historical benchmark"):
            self.direct(frame, origin="2026-01-31", cutoff="2026-01-30", source=DataSource.HISTORICAL)

    def test_research_provider_rejects_unpinned_csv(self):
        with TemporaryDirectory() as folder:
            substitute = Path(folder) / "synthetic_freight_extension.csv"
            substitute.write_bytes(b"assessment_date\n2026-01-01\n")
            with self.assertRaisesRegex(ValueError, "Observation CSV checksum mismatch"):
                ResearchCSVProvider(self.history, substitute)

    def test_legacy_default_and_sidecar_opt_out_remain_compatible(self):
        legacy = ForecastInference()
        self.assertEqual(len(legacy.horizons), 60)
        self.assertNotIn("Capesize", legacy.feature_categories["vessel_class"])
        pooled = ForecastInference(CAPESIZE_MODEL_PATH, use_vessel_calibration=False)
        actual = pooled.predict_history(self.legacy_history, "2025-09-01")
        expected = pd.read_csv(HERE.parent / "data/processed/capesize_evaluation/historical_inference.csv",
                               parse_dates=["assessment_date", "target_date"])
        pd.testing.assert_frame_equal(actual, expected, rtol=1e-13, atol=1e-13)

    def test_export_round_trip_and_refuse_overwrite(self):
        result = self.direct(self.window)
        with TemporaryDirectory() as folder:
            csv, json = export_forecasts(result, Path(folder))
            self.assertIn("research_only_unapproved_simulation", csv.name)
            self.assertEqual(pd.read_csv(csv)["forecast_id"].tolist(), result["forecast_id"].tolist())
            self.assertEqual(read_json(json), result.to_dict(orient="records"))
            with self.assertRaises(FileExistsError):
                export_forecasts(result, Path(folder))

    def test_prior_protected_artifact_checksums(self):
        audit = read_json(HERE.parent / "data/simulated_live/phase_2_2/integrity.json")
        expected = {name: item["after"] for name, item in audit["protected_file_sha256"].items()}
        expected.update(audit["review_file_sha256"])
        notebook_paths = {
            "FreightForcasting/01_dataset_inspection (1).ipynb": "FreightForcasting/notebooks/01_data_understanding/01_dataset_inspection.ipynb",
            "FreightForcasting/02_EDA.ipynb": "FreightForcasting/notebooks/01_data_understanding/02_exploratory_data_analysis.ipynb",
            "FreightForcasting/03_FeatureEngineering.ipynb": "FreightForcasting/notebooks/02_feature_engineering/01_feature_engineering_and_splits.ipynb",
            "FreightForcasting/05_WalkForwardBacktesting.ipynb": "FreightForcasting/notebooks/04_model_evaluation/01_walk_forward_backtesting.ipynb",
            "FreightForcasting/FinalModelTraining.ipynb": "FreightForcasting/notebooks/03_model_training_experiments/01_quantile_candidate_training_and_calibration.ipynb",
        }
        for relative, digest in expected.items():
            with self.subTest(file=relative):
                self.assertEqual(file_sha(ROOT / notebook_paths.get(relative, relative)), digest)
