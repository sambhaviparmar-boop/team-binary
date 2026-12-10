"""Regression coverage for Phase 2.1 diagnostics and non-release experiments."""

from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import pandas as pd

from FreightForcasting.simulated_live.generate_extension import CSV_NAME, CHECKPOINT_NAME, MANIFEST_NAME, generate_extension
from FreightForcasting.simulated_live.historical import History, build_boundary
from FreightForcasting.simulated_live.joint_freight import historical_common_offset, separate_common_level
from FreightForcasting.simulated_live.persistence_diagnostics import paired_block_interval
from FreightForcasting.simulated_live.provider import HERE, ROOT, file_sha, read_json
from FreightForcasting.simulated_live.statistics import annual_terms
from FreightForcasting.simulated_live.synthetic_provider import SyntheticProvider


DATA = HERE.parent / "data" / "simulated_live"
V2 = HERE / "specs" / "v2"


class PersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = SyntheticProvider.from_repository(V2 / "simulation_config.json", V2 / "boundary_manifest.json")
        levels = cls.reference.history.levels
        cls.logs = np.log(levels.to_numpy())
        cls.terms = annual_terms(levels.index)
        cls.years = levels.index.year.to_numpy()

    def common_fit(self, method):
        return separate_common_level(self.logs, self.terms, self.years, self.reference.joint, method)

    def test_common_fit_preserves_relative_dynamics(self):
        joint = self.common_fit("within_year_ar1")
        common = joint["common_level"]
        loading = np.asarray(common["projection"])
        weights = loading / loading.sum()
        contrasts = np.eye(len(weights)) - np.outer(loading, weights)
        np.testing.assert_allclose(weights @ joint["ar"], common["rho"] * weights, atol=1e-12)
        np.testing.assert_allclose(contrasts @ joint["ar"], contrasts @ self.reference.joint["ar"], atol=1e-12)
        np.testing.assert_allclose(contrasts @ joint["equilibrium"], contrasts @ self.reference.joint["equilibrium"], atol=1e-12)
        self.assertLess(max(abs(np.linalg.eigvals(joint["ar"]))), 1)

    def test_variogram_recovers_historical_moment_ratio(self):
        common = self.common_fit("within_year_variogram")["common_level"]
        loading = np.asarray(common["projection"])
        state = self.logs[:, np.asarray(self.reference.joint["indices"]) + 2]
        residual = state @ (loading / loading.sum()) - self.terms[:, 1:] @ np.asarray(common["equilibrium"][1:])
        def moment(lag):
            changes = (residual[lag:] - residual[:-lag])[self.years[lag:] == self.years[:-lag]]
            return np.mean(changes ** 2)
        rho = common["rho"]
        self.assertAlmostEqual(1 + rho**30 + rho**60, moment(90) / moment(30))
        self.assertNotEqual(rho, self.common_fit("within_year_ar1")["common_level"]["rho"])

    def test_historical_offset_uses_latest_year_as_release_anchor(self):
        common = self.common_fit("within_year_ar1")["common_level"]
        offsets = historical_common_offset(self.years, common)
        np.testing.assert_array_equal(offsets[(self.years[1:] == 2025) & (self.years[:-1] == 2025)], 0)
        self.assertTrue(np.any(offsets[self.years[1:] == 2022]))

    def test_unknown_common_method_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown legacy common-mode estimator"):
            self.common_fit("undefined")

    def test_moving_blocks_do_not_create_cross_block_pairs(self):
        frame = pd.DataFrame({"linear": np.arange(339) * 1.125 + 5})
        estimate = paired_block_interval(frame, 28, reps=120)
        self.assertEqual(estimate, paired_block_interval(frame, 28, reps=120))
        np.testing.assert_allclose(estimate["linear"], [1, 1], atol=1e-12)
        with self.assertRaisesRegex(ValueError, "Block size"):
            paired_block_interval(frame, 339, reps=120)

    def test_experimental_fit_replays_historical_fold(self):
        config = {**self.reference.config, "historical_end": "2024-12-31", "first_observation_date": "2025-01-01",
                  "legacy_common_process": "within_year_ar1"}
        existing = self.reference.history
        levels = existing.levels.loc[:"2024-12-31"]
        scenarios = [{**s, "historical_rows": len(levels), "closing_rate_usd_dmt": levels.iloc[-1][s["scenario_id"]]}
                     for s in existing.scenarios]
        fold = History(levels, existing.flags.reindex(levels.index), scenarios)
        provider = SyntheticProvider(config, build_boundary(config, fold), fold)
        clock = datetime(2025, 1, 12, tzinfo=timezone.utc)
        with TemporaryDirectory() as folder:
            full, batched = Path(folder) / "full", Path(folder) / "batches"
            generate_extension(provider, full, date(2025, 1, 11), now=clock)
            generate_extension(provider, batched, date(2025, 1, 5), now=clock)
            generate_extension(provider, batched, date(2025, 1, 11), now=clock)
            generate_extension(provider, batched, date(2025, 1, 11), now=clock, replay_from=date(2025, 1, 4))
            for name in (CSV_NAME, CHECKPOINT_NAME, MANIFEST_NAME):
                self.assertEqual(file_sha(batched / name), file_sha(full / name))

    def test_archived_reference_artifact_checksums(self):
        hashes = read_json(DATA / "phase2_integrity.json")["reference_artifact_file_sha256"]
        for name, expected in hashes.items():
            with self.subTest(name=name):
                self.assertEqual(file_sha(ROOT / name), expected)

    def test_full_v1_reference_replays_without_touching_archive(self):
        provider = SyntheticProvider.from_repository()
        clock = datetime(2026, 12, 6, tzinfo=timezone.utc)
        with TemporaryDirectory() as folder:
            replay = Path(folder)
            generate_extension(provider, replay, date(2026, 12, 5), now=clock)
            for name in (CSV_NAME, CHECKPOINT_NAME, MANIFEST_NAME):
                self.assertEqual(file_sha(replay / name), file_sha(DATA / "2026-12-05" / name))
