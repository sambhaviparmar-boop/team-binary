from pathlib import Path

import pandas as pd

from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH, ForecastInference
from FreightForcasting.freight_data import load_research_observations


ROOT = Path(__file__).resolve().parents[2]
BASELINE = (
    ROOT
    / "FreightForcasting"
    / "data"
    / "processed"
    / "capesize_evaluation"
    / "historical_inference.csv"
)


def test_frozen_forecast_matches_saved_pooled_regression():
    observations = load_research_observations()
    model = ForecastInference(CAPESIZE_MODEL_PATH, use_vessel_calibration=False)
    actual = model.predict_history(observations, "2025-09-01")
    expected = pd.read_csv(BASELINE, parse_dates=["assessment_date", "target_date"])

    pd.testing.assert_frame_equal(actual, expected, rtol=1e-13, atol=1e-13)
