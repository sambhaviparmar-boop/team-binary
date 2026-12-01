"""Fit and evaluate interval adjustments for the frozen Capesize LightGBM bundle."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH, ForecastInference
from FreightForcasting.freight_data import SERIES_COLUMNS, load_research_observations
from FreightForcasting.freight_features import (
    PERIODS, build_features, build_supervised, chronological_splits, model_features,
)
from FreightForcasting.train_capesize import evaluate

TAIL_ERROR = 0.10
TARGET_VESSEL = "Capesize"
EVIDENCE_PATH = CAPESIZE_MODEL_PATH.parents[1] / "capesize_evaluation" / "interval_calibration_metrics.csv"


def tail_offset(scores):
    """Return the finite-sample 90th-percentile order statistic for one tail."""
    values = np.asarray(scores)
    rank = math.ceil((len(values) + 1) * (1 - TAIL_ERROR))
    if not 1 <= rank <= len(values) or not np.isfinite(values).all():
        raise ValueError("Conformal tail scores are insufficient or nonfinite.")
    return float(np.partition(values, rank - 1)[rank - 1])


def calibration_frame(observations, horizons):
    _, end = PERIODS["validation_calibration"]
    historical = observations.loc[observations["assessment_date"].le(end)]
    frame = build_supervised(build_features(historical), horizons)
    return chronological_splits(frame)["validation_calibration"]


def fit(observations, model_path):
    model = ForecastInference(model_path, use_vessel_calibration=False)
    frame = calibration_frame(observations, model.horizons)
    features = model_features(frame, model._categories)
    scored = frame.join(model.predict(features))
    offsets = {}
    for horizon, group in scored.loc[scored["vessel_class"].eq(TARGET_VESSEL)].groupby("horizon"):
        origins = group["assessment_date"].nunique()
        scenarios = group[SERIES_COLUMNS].drop_duplicates().shape[0]
        # Require a nominal tail of at least ten dates and more than one scenario.
        # The dates are still serially dependent.
        if origins * TAIL_ERROR < 10 or scenarios < 2:
            continue
        lower = tail_offset(group["q10_raw"] - group["target"])
        upper = tail_offset(group["target"] - group["q90_raw"])
        offsets[str(horizon)] = {
            "lower": lower,
            "upper": max(upper, model._offsets[horizon]),
            "unconstrained_upper": upper,
            "rows": len(group),
            "origin_dates": origins,
            "scenarios": scenarios,
        }

    return {
        "version": 1,
        "model_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
        "method": "One-sided conformal order statistics by vessel and horizon, with no upper-bound contraction versus pooled inference",
        "calibration_period": PERIODS["validation_calibration"],
        "tail_error": TAIL_ERROR,
        "fallback": "Pooled horizon offsets for other vessel classes or insufficient calibration groups",
        "vessel_offsets": {TARGET_VESSEL: offsets},
    }


def compare(observations, model_path):
    pooled = ForecastInference(model_path, use_vessel_calibration=False)
    adjusted = ForecastInference(model_path)
    if not adjusted._vessel_offsets:
        raise ValueError("Fit the interval calibration artifact before evaluation.")
    splits = {
        "2024_calibration": calibration_frame(observations, adjusted.horizons),
        "2025_previously_inspected_test": chronological_splits(
            build_supervised(build_features(observations), adjusted.horizons)
        )["test"],
    }
    results = []
    for period, frame in splits.items():
        features = model_features(frame, adjusted._categories)
        before = pooled.predict(features, include_diagnostics=True)
        after = adjusted.predict(features, include_diagnostics=True)
        outside_scope = frame["vessel_class"].ne(TARGET_VESSEL)
        pd.testing.assert_frame_equal(before.loc[outside_scope], after.loc[outside_scope], check_exact=True)
        unchanged = ["q10_raw", "q50_pred", "q90_raw", "raw_crossing"]
        pd.testing.assert_frame_equal(before[unchanged], after[unchanged], check_exact=True)
        if not (after["q10_cal"].le(after["q50_pred"]) & after["q50_pred"].le(after["q90_cal"])).all():
            raise ValueError("Calibrated quantiles crossed.")
        for name, prediction in (("pooled", before), ("vessel_horizon", after)):
            metrics = evaluate(frame, prediction, name)
            metrics = metrics.loc[metrics["segment"].isin(["all", "source", "vessel_class"])].copy()
            metrics.insert(0, "period", period)
            tails = frame.assign(
                lower_miss=frame["target"].lt(prediction["q10_cal"]),
                upper_miss=frame["target"].gt(prediction["q90_cal"]),
            )
            rates = 100 * tails.groupby(["vessel_class", "horizon"])[["lower_miss", "upper_miss"]].mean()
            vessel_rows = metrics["segment"].eq("vessel_class")
            group_keys = pd.MultiIndex.from_frame(metrics.loc[vessel_rows, ["value", "horizon"]])
            metrics.loc[vessel_rows, ["lower_miss_pct", "upper_miss_pct"]] = rates.reindex(group_keys).to_numpy()
            results.append(metrics)
    return pd.concat(results, ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fit", "evaluate"))
    parser.add_argument("--model", type=Path, default=CAPESIZE_MODEL_PATH)
    parser.add_argument("--output", type=Path, default=EVIDENCE_PATH, help="CSV destination for evaluate")
    args = parser.parse_args()
    observations = load_research_observations()
    if args.action == "fit":
        artifact = fit(observations, args.model)
        calibration_path = args.model.with_suffix(".interval_calibration.json")
        with calibration_path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(artifact, indent=2) + "\n")
        print(json.dumps(artifact["vessel_offsets"], indent=2))
    else:
        metrics = compare(observations, args.model)
        with args.output.open("x", encoding="utf-8", newline="") as handle:
            metrics.to_csv(handle, index=False)
        test = metrics.loc[metrics["period"].eq("2025_previously_inspected_test")]
        columns = ["model", "value", "horizon", "coverage_pct", "interval_width",
                   "q10_pinball", "q50_pinball", "q90_pinball", "q50_mape_pct"]
        print(test.loc[test["segment"].eq("vessel_class"), columns].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
