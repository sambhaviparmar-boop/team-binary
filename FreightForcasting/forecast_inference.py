"""Run the saved Sprint 2 quantile models on already-engineered inputs."""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd


MODEL_PATH = Path(__file__).resolve().parent / "data" / "processed" / "models" / "quantile_models.joblib"
CATEGORICAL_FEATURES = ["route_id", "vessel_class", "commodity"]
QUANTILES = (("q10_model", 0.10), ("q50_model", 0.50), ("q90_model", 0.90))


class ForecastInference:
    """Load the trusted repository model bundle once and reuse it for inference."""

    def __init__(self, model_path=MODEL_PATH):
        self._bundle = joblib.load(model_path)
        self.feature_columns = tuple(self._bundle["feature_cols"])
        self._models = [self._bundle[name] for name, _ in QUANTILES]
        self._offsets = self._bundle["cqr_offsets"]
        if (
            len(self.feature_columns) != 30
            or len(set(self.feature_columns)) != 30
            or "horizon" not in self.feature_columns
            or self._bundle["categorical_features"] != CATEGORICAL_FEATURES
            or not set(CATEGORICAL_FEATURES).issubset(self.feature_columns)
            or set(self._offsets) != set(range(1, 61))
            or not np.isfinite(list(self._offsets.values())).all()
        ):
            raise ValueError("The model bundle does not match the Sprint 2 inference contract.")
        reference_categories = self._models[0].booster_.pandas_categorical
        for model, (_, quantile) in zip(self._models, QUANTILES):
            if (
                tuple(model.booster_.feature_name()) != self.feature_columns
                or model.booster_.pandas_categorical != reference_categories
                or model.get_params()["objective"] != "quantile"
                or model.get_params()["alpha"] != quantile
            ):
                raise ValueError("The saved quantile models disagree with the inference contract.")
        if reference_categories is None or len(reference_categories) != len(CATEGORICAL_FEATURES):
            raise ValueError("The saved models are missing their categorical levels.")
        self._categories = dict(zip(CATEGORICAL_FEATURES, reference_categories))

    def predict(self, features):
        """Predict from features available at the assessment date, with no target column.

        The caller is responsible for the point-in-time cutoff. Historical features
        produce backtest predictions. Future forecasts require an explicit as-of
        snapshot and features built only from observations available at that cutoff.
        """
        if not isinstance(features, pd.DataFrame) or tuple(features.columns) != self.feature_columns:
            raise ValueError(
                "Pass the 29 saved engineered features and horizon in their original order."
            )
        if features.empty:
            raise ValueError("At least one engineered feature row is required.")
        for name, levels in self._categories.items():
            column = features[name]
            if (
                not isinstance(column.dtype, pd.CategoricalDtype)
                or column.cat.categories.tolist() != levels
                or column.isna().any()
            ):
                raise ValueError(f"Feature {name} must use the saved categorical levels in order.")
        numeric = features.drop(columns=CATEGORICAL_FEATURES)
        if any(not pd.api.types.is_numeric_dtype(dtype) for dtype in numeric.dtypes):
            raise ValueError("All noncategorical model features must be numeric.")
        if np.isinf(numeric.to_numpy(dtype=float, na_value=np.nan)).any():
            raise ValueError("Numeric model features must not contain infinities.")
        if (
            not pd.api.types.is_integer_dtype(features["horizon"])
            or not features["horizon"].isin(self._offsets).all()
        ):
            raise ValueError("Forecast horizons must be integers from 1 to 60 days.")

        raw = np.sort(np.column_stack([model.predict(features) for model in self._models]), axis=1)
        adjustment = features["horizon"].map(self._offsets).to_numpy(dtype=float)
        low, median, high = raw.T
        return pd.DataFrame(
            {
                "q10_raw": low,
                "q50_pred": median,
                "q90_raw": high,
                "q10_cal": np.minimum(low - adjustment, median),
                "q90_cal": np.maximum(high + adjustment, median),
            },
            index=features.index,
        )
