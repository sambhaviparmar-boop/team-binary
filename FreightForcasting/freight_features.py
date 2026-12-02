"""Point-in-time freight features shared by training and historical inference."""

import numpy as np
import pandas as pd

from FreightForcasting.freight_data import SERIES_COLUMNS

RATE = "freight_rate_usd_per_tonne"
FEATURE_COLUMNS = (
    "lag_1", "lag_7", "lag_30", "rolling_mean_7", "rolling_mean_30",
    "rolling_std_7", "rolling_std_30", "bdi_lag_1", "bdi_lag_7", "bdi_rolling_mean_7",
    "bpi_lag_1", "bpi_lag_7", "bpi_rolling_mean_7", "day_of_week", "month",
    "quarter", "day_of_year", "is_weekend", *SERIES_COLUMNS, "momentum_7", "momentum_30",
    "vol_ratio_7_30", "rate_zscore_30", "regime_break_flag", "bdi_momentum_7",
    "bpi_momentum_7", "bdi_bpi_spread_ratio", "horizon",
)
HORIZONS = (30, 60)
PERIODS = {
    "train": ("2021-01-01", "2023-12-31"),
    "validation_selection": ("2024-01-01", "2024-06-30"),
    "validation_calibration": ("2024-07-01", "2024-12-31"),
    "test": ("2025-01-01", "2025-12-31"),
}


def build_features(observations):
    frame = observations[["assessment_date", *SERIES_COLUMNS, RATE, "bdi_proxy_value", "bpi_proxy_value"]].copy()
    frame["assessment_date"] = pd.to_datetime(frame["assessment_date"])
    frame = frame.sort_values([*SERIES_COLUMNS, "assessment_date"], ignore_index=True)
    grouped = frame.groupby(SERIES_COLUMNS, observed=True)
    if not grouped["assessment_date"].diff().dropna().eq(pd.Timedelta(days=1)).all():
        raise ValueError("Feature engineering requires contiguous, unique daily dates per scenario.")
    for lag in (1, 7, 30):
        frame[f"lag_{lag}"] = grouped[RATE].shift(lag)
    for days in (7, 30):
        frame[f"rolling_mean_{days}"] = grouped[RATE].transform(lambda values: values.shift(1).rolling(days).mean())
        frame[f"rolling_std_{days}"] = grouped[RATE].transform(lambda values: values.shift(1).rolling(days).std())
    for proxy in ("bdi", "bpi"):
        values = grouped[f"{proxy}_proxy_value"]
        frame[f"{proxy}_lag_1"] = values.shift(1)
        frame[f"{proxy}_lag_7"] = values.shift(7)
        frame[f"{proxy}_rolling_mean_7"] = values.transform(lambda series: series.shift(1).rolling(7).mean())
        frame[f"{proxy}_momentum_7"] = (
            (frame[f"{proxy}_lag_1"] - frame[f"{proxy}_lag_7"]) / (frame[f"{proxy}_lag_7"] + 1e-6)
        )
    calendar = frame["assessment_date"].dt
    for field in ("day_of_week", "month", "quarter", "day_of_year"):
        frame[field] = getattr(calendar, field)
    frame["is_weekend"] = frame["day_of_week"].ge(5).astype(int)
    for lag in (7, 30):
        frame[f"momentum_{lag}"] = (frame["lag_1"] - frame[f"lag_{lag}"]) / frame[f"lag_{lag}"]
    frame["vol_ratio_7_30"] = frame["rolling_std_7"] / (frame["rolling_std_30"] + 1e-6)
    frame["rate_zscore_30"] = (frame["lag_1"] - frame["rolling_mean_30"]) / (frame["rolling_std_30"] + 1e-6)
    frame["regime_break_flag"] = frame["rate_zscore_30"].abs().gt(2).astype(float)
    frame["bdi_bpi_spread_ratio"] = frame["bdi_lag_1"] / (frame["bpi_lag_1"] + 1e-6)
    return frame


def build_supervised(features, horizons=HORIZONS):
    grouped = features.groupby(SERIES_COLUMNS, observed=True)
    parts = []
    for horizon in horizons:
        part = features[["assessment_date", *FEATURE_COLUMNS[:-1]]].copy()
        part["horizon"] = horizon
        part["target"] = grouped[RATE].shift(-horizon)
        part["target_date"] = part["assessment_date"] + pd.Timedelta(days=horizon)
        parts.append(part)
    return pd.concat(parts, ignore_index=True).dropna(subset=["target", "lag_30"])


def chronological_splits(supervised):
    splits = {}
    for name, (start, end) in PERIODS.items():
        origin = supervised["assessment_date"].between(start, end)
        target = supervised["target_date"].between(start, end)
        splits[name] = supervised.loc[origin & target].reset_index(drop=True)
    return splits


def model_features(frame, categories):
    features = frame.loc[:, list(FEATURE_COLUMNS)].copy()
    for name, levels in categories.items():
        if not frame[name].isin(levels).all():
            raise ValueError(f"Unseen category in {name}.")
        features[name] = pd.Categorical(frame[name], categories=levels)
    numeric = features.drop(columns=SERIES_COLUMNS).to_numpy(dtype=float)
    if np.isinf(numeric).any():
        raise ValueError("Engineered features contain an infinity.")
    return features
