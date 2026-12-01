"""Retrain the pooled Sprint 2 LightGBM models for Capesize on 30/60-day targets."""

import argparse
import json
import platform
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import mean_pinball_loss

from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH, MODEL_PATH, QUANTILES, ForecastInference
from FreightForcasting.freight_data import SERIES_COLUMNS, load_freight_observations, load_research_observations
from FreightForcasting.freight_features import (
    FEATURE_COLUMNS, HORIZONS, PERIODS, build_features, build_supervised, chronological_splits, model_features,
)


def coverage_offset(scores):
    scores = np.sort(np.asarray(scores))
    rank = min(len(scores), int(np.ceil((len(scores) + 1) * .80)))
    return float(scores[rank - 1])


def evaluate(frame, prediction, model_name):
    scored = pd.concat([frame.reset_index(drop=True), prediction.reset_index(drop=True)], axis=1)
    segments = {
        "all": [("all", scored)],
        "source": list(scored.groupby(np.where(scored["vessel_class"].eq("Capesize"), "capesize", "original"))),
    }
    segments.update({name: list(scored.groupby(name, observed=True)) for name in SERIES_COLUMNS})
    segments["scenario"] = list(scored.groupby(SERIES_COLUMNS, observed=True))
    rows = []
    for dimension, members in segments.items():
        for label, member in members:
            for horizon, group in member.groupby("horizon"):
                actual = group["target"]
                low, median, high = (group[name] for name in ("q10_cal", "q50_pred", "q90_cal"))
                error = median - actual
                rows.append({
                    "model": model_name, "segment": dimension, "value": "|".join(label) if isinstance(label, tuple) else label,
                    "horizon": horizon, "n": len(group),
                    "q10_pinball": mean_pinball_loss(actual, low, alpha=.10),
                    "q50_pinball": mean_pinball_loss(actual, median, alpha=.50),
                    "q90_pinball": mean_pinball_loss(actual, high, alpha=.90),
                    "q50_mae": error.abs().mean(), "q50_rmse": np.sqrt(error.pow(2).mean()),
                    "q50_mape_pct": 100 * (error.abs() / actual).mean(),
                    "coverage_pct": 100 * ((actual >= low) & (actual <= high)).mean(),
                    "interval_width": (high - low).mean(),
                    "raw_crossing_pct": 100 * group["raw_crossing"].mean(),
                    "served_crossing_pct": 100 * ((low > median) | (median > high)).mean(),
                    "raw_coverage_pct": 100 * ((actual >= group["q10_raw"]) & (actual <= group["q90_raw"])).mean(),
                })
    return pd.DataFrame(rows)


def persistence(calibration, test):
    offsets = {}
    for horizon, group in calibration.groupby("horizon"):
        errors = group["target"] - group["lag_1"]
        low, high = errors.quantile([.1, .9])
        offsets[horizon] = (min(low, 0), max(high, 0))
    median = test["lag_1"]
    low = (median + test["horizon"].map({h: pair[0] for h, pair in offsets.items()})).clip(lower=1e-6)
    high = median + test["horizon"].map({h: pair[1] for h, pair in offsets.items()})
    return pd.DataFrame(dict(q10_cal=low, q50_pred=median, q90_cal=high, q10_raw=low, q90_raw=high, raw_crossing=False))


def train(observations, model_path, evidence, input_kind):
    if model_path.exists() or evidence.exists():
        raise FileExistsError("Choose new model and evidence paths.")
    splits = chronological_splits(build_supervised(build_features(observations)))
    train_set, selection, calibration, test = (splits[name] for name in PERIODS)
    categories = {name: sorted(train_set[name].unique()) for name in SERIES_COLUMNS}
    x_train = model_features(train_set, categories)
    x_selection = model_features(selection, categories)
    x_calibration = model_features(calibration, categories)
    x_test = model_features(test, categories)
    previous = ForecastInference(MODEL_PATH)
    if previous.feature_columns != FEATURE_COLUMNS:
        raise ValueError("Feature contract differs from the original Sprint 2 bundle.")
    bundle = {
        "engine": "LightGBM quantile", "horizons": HORIZONS, "rate_floor": 1e-6,
        "feature_cols": list(FEATURE_COLUMNS), "categorical_features": SERIES_COLUMNS,
    }
    for key, alpha in QUANTILES:
        model = lgb.LGBMRegressor(
            objective="quantile", alpha=alpha, n_estimators=1000, learning_rate=.03,
            num_leaves=15, min_child_samples=50, subsample=.8, subsample_freq=1,
            colsample_bytree=.8, reg_lambda=2., random_state=42, n_jobs=4,
            deterministic=True, force_col_wise=True, verbosity=-1,
        )
        model.fit(x_train, train_set["target"], eval_set=[(x_selection, selection["target"])],
                  categorical_feature=SERIES_COLUMNS, callbacks=[lgb.early_stopping(100, verbose=False)])
        bundle[key] = model
        print(f"{key}: selected iteration {model.best_iteration_}", flush=True)
    cal_predictions = np.sort(np.column_stack([bundle[key].predict(x_calibration) for key, _ in QUANTILES]), axis=1)
    residual = np.maximum(cal_predictions[:, 0] - calibration["target"], calibration["target"] - cal_predictions[:, 2])
    bundle["cqr_offsets"] = {
        int(horizon): coverage_offset(residual.loc[group.index])
        for horizon, group in calibration.groupby("horizon")
    }

    model_path.parent.mkdir(parents=True, exist_ok=True)
    staging = model_path.with_suffix(".candidate")
    with staging.open("xb") as handle:
        joblib.dump(bundle, handle)
    model = ForecastInference(staging)
    predictions = model.predict(x_test, include_diagnostics=True)
    original = test.loc[test["vessel_class"].ne("Capesize")].reset_index(drop=True)
    previous_levels = {name: sorted(original[name].unique()) for name in SERIES_COLUMNS}
    previous_forecast = previous.predict(model_features(original, previous_levels), include_diagnostics=True)
    metrics = pd.concat([
        evaluate(test, predictions, "capesize_pooled"),
        evaluate(test, persistence(calibration, test), "lag_1_persistence"),
        evaluate(original, previous_forecast, "previous_sprint2_bundle"),
    ], ignore_index=True)
    demo = model.predict_history(observations, "2025-09-01")
    if (demo.duplicated([*SERIES_COLUMNS, "horizon"]).any()
            or len(demo) != len(observations[SERIES_COLUMNS].drop_duplicates()) * len(HORIZONS)
            or not (demo["target_date"] - demo["assessment_date"]).dt.days.eq(demo["horizon"]).all()
            or not demo["target_date"].le(pd.to_datetime(observations["assessment_date"]).max()).all()
            or not demo["q10_cal"].gt(0).all()
            or not demo["q10_cal"].le(demo["q50_pred"]).all()
            or not demo["q50_pred"].le(demo["q90_cal"]).all()):
        raise ValueError("Historical inference verification failed.")
    if not np.isfinite(metrics.select_dtypes("number")).all().all():
        raise ValueError("Nonfinite evaluation metric.")
    evidence.mkdir(parents=True)
    metrics.to_csv(evidence / "metrics.csv", index=False)
    demo.to_csv(evidence / "historical_inference.csv", index=False)
    manifest = {
        "input": input_kind, "python": platform.python_version(), "lightgbm": lgb.__version__,
        "pandas": pd.__version__, "numpy": np.__version__, "joblib": joblib.__version__,
        "observation_rows": len(observations), "scenarios": len(observations[SERIES_COLUMNS].drop_duplicates()),
        "horizons": HORIZONS, "feature_columns": FEATURE_COLUMNS, "categories": categories,
        "splits": {name: {"period": PERIODS[name], "rows": len(frame)} for name, frame in splits.items()},
        "best_iterations": {key: bundle[key].best_iteration_ for key, _ in QUANTILES},
        "cqr_offsets": bundle["cqr_offsets"],
    }
    (evidence / "training_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    staging.rename(model_path)
    columns = ["model", "segment", "value", "horizon", "n", "q50_mape_pct", "coverage_pct"]
    summary = metrics["segment"].eq("all") | metrics["segment"].eq("source")
    print(metrics.loc[summary, columns].round(3).to_string(index=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", choices=("database", "research"), default="database")
    parser.add_argument("--model", type=Path, default=CAPESIZE_MODEL_PATH)
    parser.add_argument("--evidence", type=Path, default=CAPESIZE_MODEL_PATH.parents[1] / "capesize_evaluation")
    args = parser.parse_args()
    observations = load_freight_observations(require_capesize=True) if args.input == "database" else load_research_observations()
    train(observations, args.model, args.evidence, args.input)


if __name__ == "__main__":
    main()
