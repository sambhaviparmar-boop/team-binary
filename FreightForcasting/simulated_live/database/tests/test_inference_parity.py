"""Compare the isolated database and established CSV paths at the frozen model boundary."""

from datetime import date
import json
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from FreightForcasting.freight_features import FEATURE_COLUMNS
from FreightForcasting.simulated_live.csv_provider import ResearchCSVProvider
from FreightForcasting.simulated_live.forecast_contract import RESEARCH_ONLY, require_operational_approval
from FreightForcasting.simulated_live.inference import (
    CALIBRATION_SHA, MODEL_SHA, DateIndependentInference, forecast_window, validate_window,
)
from FreightForcasting.simulated_live.provider import DAY

from test_provider import fixture, omit_rows, verify_canonical


QUANTILES = ["q10", "q50", "q90"]
PROVIDER_FIELDS = ["forecast_id", "data_provider_version", "data_source_classification", "generated_at_utc"]


class IsolatedInferenceParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = fixture()
        cls.addClassCleanup(verify_canonical, cls.fx)
        cls.service = DateIndependentInference()
        cls.frozen_csv = ResearchCSVProvider(cls.fx.historical)

    def predict(self, provider, origin):
        with patch.object(self.service._model, "predict", wraps=self.service._model.predict) as call:
            result = self.service.forecast_provider(provider, origin=origin, cutoff=origin - DAY)
        return result, call.call_args.args[0]

    def test_exact_model_input_features_and_quantiles_for_each_origin(self):
        origins = sorted({
            date(2025, 9, 1), date(2026, 1, 1), date(2026, 1, 15), date(2026, 6, 1),
            date(2026, 9, 1), date(2026, 12, 6), date(2026, 12, 7), self.fx.origin,
        })
        for origin in (value for value in origins if value <= self.fx.origin):
            with self.subTest(origin=origin):
                csv = (self.fx.historical if origin <= date(2026, 1, 1) else
                       self.frozen_csv if origin <= date(2026, 12, 6) else self.fx.rolling)
                _, cutoff, start = forecast_window(origin, origin - DAY)
                db_snap = self.fx.provider.read_observations(start.date(), cutoff.date())
                csv_snap = csv.read_observations(start.date(), cutoff.date())
                registry = self.fx.historical.scenario_registry()
                pd.testing.assert_frame_equal(
                    validate_window(db_snap.observations, start, cutoff, registry),
                    validate_window(csv_snap.observations, start, cutoff, registry), check_exact=True,
                )
                db, db_features = self.predict(self.fx.provider, origin)
                expected, csv_features = self.predict(csv, origin)
                self.assertEqual(tuple(db_features.columns), FEATURE_COLUMNS)
                pd.testing.assert_frame_equal(db_features, csv_features, check_exact=True, check_categorical=True)
                pd.testing.assert_frame_equal(db.drop(columns=PROVIDER_FIELDS), expected.drop(columns=PROVIDER_FIELDS),
                                              check_exact=True)
                delta = np.abs(db[QUANTILES].to_numpy() - expected[QUANTILES].to_numpy())
                self.assertEqual((len(db), delta.size, float(delta.max())), (24, 72, 0.0))
                self.assertFalse(set(db["forecast_id"]) & set(expected["forecast_id"]))
                self.assertTrue(db["model_checksum"].eq(MODEL_SHA).all())
                self.assertTrue(db["calibration_checksum"].eq(CALIBRATION_SHA).all())
                self.assertTrue(db["observation_cutoff"].eq(cutoff.date().isoformat()).all())
                if origin > date(2026, 1, 1):
                    self.assertTrue(db["forecast_status"].eq(RESEARCH_ONLY).all())
                    with self.assertRaisesRegex(ValueError, "no operational approval"):
                        require_operational_approval(db)
                print("Parity:", json.dumps({"origin": origin.isoformat(), "cutoff": cutoff.date().isoformat(),
                                            "rows": len(db), "quantiles": delta.size,
                                            "ordered_features": len(db_features.columns), "max_abs_difference": float(delta.max())}),
                      flush=True)

    def test_changes_on_origin_day_and_future_do_not_change_features_or_predictions(self):
        origin = date(2026, 9, 1)
        owner = self.fx.owner
        baseline, baseline_features = self.predict(self.fx.provider, origin)
        with omit_rows(owner, "research.synthetic_freight_observations", "assessment_date IN (%s, %s)",
                       (origin, origin + DAY)):
            without_future, without_features = self.predict(self.fx.provider, origin)
        pd.testing.assert_frame_equal(baseline_features, without_features, check_exact=True)
        pd.testing.assert_frame_equal(baseline.drop(columns="generated_at_utc"),
                                      without_future.drop(columns="generated_at_utc"), check_exact=True)
        owner.execute("""
            CREATE TEMP TABLE provider_future_rates AS
            SELECT record_id, freight_rate_usd_per_tonne FROM research.synthetic_freight_observations
            WHERE assessment_date IN (%s, %s)
        """, (origin, origin + DAY))
        try:
            count = owner.execute("""
                UPDATE research.synthetic_freight_observations AS f
                SET freight_rate_usd_per_tonne = f.freight_rate_usd_per_tonne + 100
                FROM pg_temp.provider_future_rates AS changed WHERE f.record_id = changed.record_id
            """).rowcount
            self.assertEqual(count, 24)
            updated, updated_features = self.predict(self.fx.provider, origin)
            pd.testing.assert_frame_equal(baseline_features, updated_features, check_exact=True)
            pd.testing.assert_frame_equal(baseline.drop(columns="generated_at_utc"),
                                          updated.drop(columns="generated_at_utc"), check_exact=True)
        finally:
            owner.execute("""
                UPDATE research.synthetic_freight_observations AS f
                SET freight_rate_usd_per_tonne = changed.freight_rate_usd_per_tonne
                FROM pg_temp.provider_future_rates AS changed WHERE f.record_id = changed.record_id
            """)
            owner.execute("DROP TABLE pg_temp.provider_future_rates")
