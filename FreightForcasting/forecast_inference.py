"""Run the saved Sprint 2 quantile models on already-engineered inputs."""

import hashlib
from io import BytesIO
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd


MODEL_PATH = Path(__file__).resolve().parent / "data" / "processed" / "models" / "quantile_models.joblib"
CAPESIZE_MODEL_PATH = MODEL_PATH.parent / "quantile_models_capesize.joblib"
CATEGORICAL_FEATURES = ["route_id", "vessel_class", "commodity"]
QUANTILES = (("q10_model", 0.10), ("q50_model", 0.50), ("q90_model", 0.90))


def _verified_bytes(path, expected):
    if not path.is_file():
        raise ValueError(f"Required inference artifact is missing: {path.name}.")
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError(f"Inference artifact checksum mismatch: {path.name}.")
    return content


class ForecastInference:
    """Load the trusted repository model bundle once and reuse it for inference."""

    def __init__(self, model_path=MODEL_PATH, *, use_vessel_calibration=True, artifact_checksums=None):
        model_path = Path(model_path)
        calibration_path = model_path.with_suffix(".interval_calibration.json")
        if artifact_checksums is None:
            self._bundle = joblib.load(model_path)
        else:
            if not use_vessel_calibration:
                raise ValueError("Verified inference requires vessel calibration.")
            model_sha, calibration_sha = artifact_checksums
            model_bytes = _verified_bytes(model_path, model_sha)
            calibration = json.loads(_verified_bytes(calibration_path, calibration_sha))
            self._bundle = joblib.load(BytesIO(model_bytes))
        self.feature_columns = tuple(self._bundle["feature_cols"])
        self._models = [self._bundle[name] for name, _ in QUANTILES]
        self._offsets = self._bundle["cqr_offsets"]
        self.horizons = tuple(self._bundle.get("horizons", range(1, 61)))
        self._rate_floor = self._bundle.get("rate_floor")
        if (
            len(self.feature_columns) != 30
            or len(set(self.feature_columns)) != 30
            or "horizon" not in self.feature_columns
            or self._bundle["categorical_features"] != CATEGORICAL_FEATURES
            or not set(CATEGORICAL_FEATURES).issubset(self.feature_columns)
            or set(self._offsets) != set(self.horizons)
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
        self._vessel_offsets = {}
        if artifact_checksums is not None:
            self._vessel_offsets = self._load_vessel_offsets(calibration, model_sha)
        elif use_vessel_calibration and calibration_path.is_file():
            calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
            self._vessel_offsets = self._load_vessel_offsets(calibration, hashlib.sha256(model_path.read_bytes()).hexdigest())

    @property
    def feature_categories(self):
        """Return the saved category levels in booster order."""
        return {name: levels.copy() for name, levels in self._categories.items()}

    def _load_vessel_offsets(self, calibration, model_sha):
        if calibration["version"] != 1 or calibration["model_sha256"] != model_sha:
            raise ValueError("Interval calibration does not match the saved model bundle.")
        offsets = {}
        for vessel, horizons in calibration["vessel_offsets"].items():
            if vessel not in self._categories["vessel_class"]:
                raise ValueError(f"Unsupported vessel in interval calibration: {vessel}.")
            for horizon_key, tails in horizons.items():
                horizon = int(horizon_key)
                lower, upper = tails["lower"], tails["upper"]
                if horizon not in self._offsets or not np.isfinite([lower, upper]).all():
                    raise ValueError(f"Invalid interval calibration for {vessel}, horizon {horizon}.")
                offsets[vessel, horizon] = (lower, upper)
        return offsets

    def predict(self, features, *, include_diagnostics=False):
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
            raise ValueError(f"Forecast horizons must be integers supported by this bundle: {self.horizons}.")

        predictions = np.column_stack([model.predict(features) for model in self._models])
        if not np.isfinite(predictions).all():
            raise ValueError("Models returned nonfinite rates.")
        crossing = (np.diff(predictions, axis=1) < 0).any(axis=1)
        raw = np.sort(predictions, axis=1)
        if self._rate_floor is not None:
            raw = np.maximum(raw, self._rate_floor)
        pooled = features["horizon"].map(self._offsets).to_numpy(dtype=float)
        lower_adjustment, upper_adjustment = pooled.copy(), pooled.copy()
        for (vessel, horizon), (lower_offset, upper_offset) in self._vessel_offsets.items():
            mask = (features["vessel_class"].eq(vessel) & features["horizon"].eq(horizon)).to_numpy()
            lower_adjustment[mask] = lower_offset
            upper_adjustment[mask] = upper_offset
        low, median, high = raw.T
        result = pd.DataFrame(
            {
                "q10_raw": low,
                "q50_pred": median,
                "q90_raw": high,
                "q10_cal": np.minimum(low - lower_adjustment, median),
                "q90_cal": np.maximum(high + upper_adjustment, median),
            },
            index=features.index,
        )
        if self._rate_floor is not None:
            result["q10_cal"] = result["q10_cal"].clip(lower=self._rate_floor)
        if include_diagnostics:
            result["raw_crossing"] = crossing
        return result

    def predict_history(self, observations, origin_date):
        """Build point-in-time features and report dated historical forecasts."""
        from FreightForcasting.freight_features import FEATURE_COLUMNS, build_features, model_features

        origin = pd.Timestamp(origin_date)
        dated = pd.to_datetime(observations["assessment_date"])
        snapshot = build_features(observations.loc[dated <= origin])
        selected = snapshot[snapshot["assessment_date"].eq(origin) & snapshot["lag_30"].notna()]
        if selected.empty:
            raise ValueError("Historical origin is missing or has insufficient feature history.")
        if tuple(self.feature_columns) != FEATURE_COLUMNS:
            raise ValueError("The model bundle uses a different feature contract.")
        frame = selected.loc[selected.index.repeat(len(self.horizons))].reset_index(drop=True)
        frame["horizon"] = np.tile(self.horizons, len(selected))
        frame["target_date"] = origin + pd.to_timedelta(frame["horizon"], unit="D")
        forecast = self.predict(model_features(frame, self._categories))
        metadata = frame[["assessment_date", "target_date", "horizon", *CATEGORICAL_FEATURES]]
        return pd.concat([metadata, forecast], axis=1)
