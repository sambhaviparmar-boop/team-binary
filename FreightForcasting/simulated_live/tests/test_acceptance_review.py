"""Regression checks for finite-sample review calculations."""

from datetime import date
import unittest

import numpy as np
import pandas as pd

from FreightForcasting.simulated_live.acceptance_review import (
    RELEASE, SPEC, OriginalScreen, autocorrelations, wilson,
)
from FreightForcasting.simulated_live.acceptance_uncertainty import stationary_pair_interval
from FreightForcasting.simulated_live.generate_extension import CSV_NAME, read_observations
from FreightForcasting.simulated_live.provider import read_json
from FreightForcasting.simulated_live.synthetic_provider import SyntheticProvider
from FreightForcasting.simulated_live.validate_extension import validate_observations


class AcceptanceReviewTests(unittest.TestCase):
    def test_archived_canonical_screen_parity(self):
        provider = SyntheticProvider.from_repository(SPEC / "simulation_config.json", SPEC / "boundary_manifest.json")
        frame, flags = validate_observations(read_observations(RELEASE / CSV_NAME), provider, date(2026, 12, 5))
        archived = read_json(RELEASE / "statistical_comparison.json")
        screen = OriginalScreen(provider, archived)
        actual = screen.evaluate(frame, flags)
        np.testing.assert_allclose(actual["values"], [x["actual"] for x in archived["comparisons"]], rtol=0, atol=1e-12)
        self.assertEqual(actual["outside_by_family"]["level persistence"], 7)
        self.assertEqual(len(actual["severe_indices"]), 1)
        self.assertTrue(actual["material"])

    def test_autocorrelation_uses_separately_centered_pairs(self):
        series = pd.Series([1., 11., 3., 4., 7., 21.])
        for lag in (1, 2, 3):
            self.assertAlmostEqual(autocorrelations(series.to_numpy(), lag), series.autocorr(lag))

    def test_stationary_bootstrap_keeps_joint_pair_indices(self):
        series = pd.Series(np.sin(np.linspace(0, 25, 120)) + np.linspace(0, 1, 120))
        frame = pd.DataFrame({"left": series, "right": 7 - 3 * series})
        intervals = stationary_pair_interval(frame, 14, 100, np.random.default_rng(7))
        np.testing.assert_allclose(intervals["left"], intervals["right"], atol=1e-12)

    def test_wilson_handles_all_hits_and_no_hits(self):
        self.assertEqual(wilson(0, 256)["wilson_95"][0], 0)
        self.assertEqual(wilson(256, 256)["wilson_95"][1], 1)
