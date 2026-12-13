"""Date-independent, point-in-time scoring with the frozen Capesize model."""

from datetime import date, datetime, timezone
import re

import numpy as np
import pandas as pd

from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH, ForecastInference
from FreightForcasting.freight_features import FEATURE_COLUMNS, HORIZONS, build_features, model_features

from .csv_provider import HistoricalCSVProvider
from .forecast_contract import FORECAST_COLUMNS, STATUS_BY_SOURCE, DataSource, ObservationProvider, validate_offline_output
from .provider import PROXIES, RATE, SCENARIO_COLUMNS, UNIT, object_sha, scenario_id


MODEL_SHA = "8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6"
CALIBRATION_SHA = "8cb7db85b5031db9b6f68398bb19200e501fd4d50c9d597730a0f7e1565e1538"
MODEL_VERSION = "freightiq-capesize-frozen-30-60-v1"
CALIBRATION_VERSION = 1
LOOKBACK_DAYS = 30
MODEL_OBSERVATIONS = ("assessment_date", *SCENARIO_COLUMNS, RATE, *PROXIES)
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def calendar_date(value):
    if not isinstance(value, (str, date)) or (isinstance(value, str) and not ISO_DATE.fullmatch(value)):
        raise ValueError("Forecast origin and observation cutoff must be ISO dates (YYYY-MM-DD).")
    timestamp = pd.Timestamp(value)
    if pd.isna(timestamp) or timestamp.tzinfo is not None or timestamp != timestamp.normalize():
        raise ValueError("Forecast origin and observation cutoff must be timezone-naive calendar dates.")
    return timestamp


def forecast_window(origin, cutoff):
    origin, cutoff = calendar_date(origin), calendar_date(cutoff)
    if cutoff >= origin:
        raise ValueError("Observation cutoff must precede the forecast origin.")
    if cutoff < origin - pd.Timedelta(days=1):
        raise ValueError("Insufficient history at this cutoff: the 30-day window must end on origin minus one day.")
    return origin, cutoff, origin - pd.Timedelta(days=LOOKBACK_DAYS)


def validate_window(observations, start, cutoff, registry):
    if not isinstance(observations, pd.DataFrame) or not observations.columns.is_unique:
        raise ValueError("Observations must be a DataFrame with unique columns.")
    if not set(MODEL_OBSERVATIONS) <= set(observations):
        raise ValueError("Observations are missing required dates, scenario keys, rates or proxies.")
    supplied_dates = observations["assessment_date"]
    if supplied_dates.map(lambda value: isinstance(value, str) and not ISO_DATE.fullmatch(value)).any():
        raise ValueError("Assessment date strings must be full ISO calendar dates.")
    dates = pd.to_datetime(supplied_dates, format="ISO8601", errors="raise")
    if dates.isna().any() or dates.dt.tz is not None or not dates.eq(dates.dt.normalize()).all():
        raise ValueError("Assessment dates must be valid timezone-naive calendar dates.")
    mask = dates.between(start, cutoff)
    metadata = ["origin_port", "destination_port", "rate_unit"]
    optional = [field for field in [*metadata, "record_id"] if field in observations]
    window = observations.loc[mask, [*MODEL_OBSERVATIONS, *optional]].copy().assign(assessment_date=dates[mask])
    actual_days = pd.DatetimeIndex(window["assessment_date"].unique()).sort_values()
    expected_days = pd.date_range(start, cutoff, freq="D")
    missing = expected_days.difference(actual_days)
    if len(missing):
        raise ValueError(f"Insufficient history or missing date: {missing[0].date()} is required in the 30-day window.")
    scenario_cols = list(SCENARIO_COLUMNS)
    key_cols = ["assessment_date", *scenario_cols]
    if window.duplicated(key_cols).any():
        raise ValueError("Duplicate scenario-date observation in the forecast window.")
    if "record_id" in window and (window["record_id"].isna().any() or window["record_id"].duplicated().any()
                                 or window["record_id"].astype(str).str.strip().eq("").any()):
        raise ValueError("Missing or duplicate observation record ID in the forecast window.")
    allowed = registry.rename(columns={name: f"expected_{name}" for name in metadata})
    matched = window.merge(allowed, on=scenario_cols, how="left", validate="many_to_one")
    if matched["expected_rate_unit"].isna().any():
        raise ValueError("Invalid scenario key for the frozen 12-scenario model.")
    counts = matched.groupby("assessment_date").size()
    if not counts.eq(len(registry)).all():
        raise ValueError(f"Missing scenario on {counts[counts.ne(len(registry))].index[0].date()}.")
    for field in metadata:
        if field in matched and not matched[field].eq(matched[f"expected_{field}"]).all():
            raise ValueError(f"Observation {field} disagrees with the historical scenario registry.")
    for field in (RATE, *PROXIES):
        if matched[field].map(lambda x: isinstance(x, (bool, np.bool_))).any():
            raise ValueError(f"{field} must be finite and positive numeric data.")
        matched[field] = pd.to_numeric(matched[field], errors="coerce").astype(float)
        if not np.isfinite(matched[field]).all() or not matched[field].gt(0).all():
            raise ValueError(f"{field} must be finite and positive numeric data.")
    if not matched.groupby("assessment_date")[list(PROXIES)].nunique().eq(1).all().all():
        raise ValueError("BDI and BPI proxy values must be shared across scenarios on each date.")
    columns = [*MODEL_OBSERVATIONS, *(["record_id"] if "record_id" in matched else [])]
    return matched[columns].sort_values(key_cols, ignore_index=True)


def snapshot_checksum(window):
    values = window.loc[:, list(MODEL_OBSERVATIONS)].copy()
    values["assessment_date"] = values["assessment_date"].dt.strftime("%Y-%m-%d")
    return object_sha({"columns": MODEL_OBSERVATIONS, "observations": values.to_numpy().tolist()})


def feature_input(window, origin):
    """Add calendar and scenario keys for the origin, with null observation values."""
    observed = window.loc[:, list(MODEL_OBSERVATIONS)]
    requested = observed.loc[:, list(SCENARIO_COLUMNS)].drop_duplicates().assign(assessment_date=origin)
    requested = requested.assign(**{name: np.nan for name in (RATE, *PROXIES)})
    return pd.concat([observed, requested], ignore_index=True)


class DateIndependentInference:
    def __init__(self, model_path=CAPESIZE_MODEL_PATH):
        self._model = ForecastInference(model_path, artifact_checksums=(MODEL_SHA, CALIBRATION_SHA))
        if self._model.feature_columns != FEATURE_COLUMNS or self._model.horizons != HORIZONS:
            raise ValueError("The frozen model does not match the expected features or horizons.")
        self._historical = HistoricalCSVProvider()
        self._registry = self._historical.scenario_registry()
        if len(self._registry) != 12 or set(self._registry["rate_unit"]) != {UNIT}:
            raise ValueError("The frozen model requires the 12-scenario USD/DMT registry.")

    def forecast_provider(self, provider: ObservationProvider, *, origin, cutoff):
        origin, cutoff, start = forecast_window(origin, cutoff)
        snapshot = provider.read_observations(start.date(), cutoff.date())
        return self.forecast(snapshot.observations, origin=origin, cutoff=cutoff,
                             data_source_classification=snapshot.data_source_classification,
                             data_provider_version=snapshot.data_provider_version)

    def forecast(self, observations, *, origin, cutoff, data_source_classification, data_provider_version):
        source = DataSource(data_source_classification)
        if not isinstance(data_provider_version, str) or not data_provider_version.strip():
            raise ValueError("A nonempty data provider version is required.")
        origin, cutoff, start = forecast_window(origin, cutoff)
        window = validate_window(observations, start, cutoff, self._registry)
        checksum = snapshot_checksum(window)
        if source is DataSource.HISTORICAL:
            trusted = self._historical.read_observations(start.date(), cutoff.date()).observations
            if len(trusted) != len(window):
                raise ValueError("Historical replay classification requires a window from the pinned historical benchmark.")
            trusted = validate_window(trusted, start, cutoff, self._registry)
            if (checksum != snapshot_checksum(trusted) or
                    ("record_id" in window and not window["record_id"].eq(trusted["record_id"]).all())):
                raise ValueError("Historical replay classification requires the exact pinned benchmark observations.")

        features = build_features(feature_input(window, origin))
        selected = features.loc[features["assessment_date"].eq(origin)]
        rows = selected.loc[selected.index.repeat(len(HORIZONS))].reset_index(drop=True)
        rows["horizon"] = np.tile(HORIZONS, len(selected))
        inputs = model_features(rows, self._model.feature_categories)
        if len(inputs) != 24 or inputs.isna().any().any():
            raise ValueError("A complete forecast requires 24 rows with all input features present.")
        output = self._model.predict(inputs, include_diagnostics=True)
        keys = rows[[*SCENARIO_COLUMNS, "horizon"]].merge(self._registry, on=list(SCENARIO_COLUMNS), validate="many_to_one")
        generated = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        origin_text, cutoff_text = origin.date().isoformat(), cutoff.date().isoformat()
        identifiers = [source.value, data_provider_version, origin_text, cutoff_text, checksum, MODEL_SHA, CALIBRATION_SHA]
        records = []
        for key, prediction in zip(keys.itertuples(index=False), output.itertuples(index=False)):
            name = scenario_id((key.route_id, key.vessel_class, key.commodity))
            records.append({
                "forecast_id": "FIQ-FORECAST-" + object_sha([*identifiers, name, key.horizon]),
                "forecast_origin": origin_text, "observation_cutoff": cutoff_text,
                "target_date": (origin + pd.Timedelta(days=key.horizon)).date().isoformat(),
                "horizon_days": key.horizon, "scenario_id": name, "route_id": key.route_id,
                "origin_port": key.origin_port, "destination_port": key.destination_port,
                "vessel_class": key.vessel_class, "commodity": key.commodity,
                "q10": prediction.q10_cal, "q50": prediction.q50_pred, "q90": prediction.q90_cal,
                "freight_rate_unit": key.rate_unit, "data_source_classification": source.value,
                "data_provider_version": data_provider_version, "input_snapshot_checksum": checksum,
                "model_version": MODEL_VERSION, "model_checksum": MODEL_SHA,
                "calibration_version": CALIBRATION_VERSION, "calibration_checksum": CALIBRATION_SHA,
                "raw_quantile_crossing": prediction.raw_crossing,
                "forecast_status": STATUS_BY_SOURCE[source], "generated_at_utc": generated,
            })
        forecasts = pd.DataFrame(records, columns=FORECAST_COLUMNS)
        validate_offline_output(forecasts)
        return forecasts
