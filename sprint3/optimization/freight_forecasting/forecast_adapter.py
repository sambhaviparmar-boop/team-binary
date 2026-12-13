"""Typed adapter for the frozen Sprint 2 Capesize-inclusive forecast bundle."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
import hashlib
import math
from pathlib import Path
from typing import Mapping, Protocol

import pandas as pd

from FreightForcasting.forecast_inference import (
    CAPESIZE_MODEL_PATH,
    ForecastInference,
)
from FreightForcasting.freight_data import (
    load_freight_observations,
    load_research_observations,
)
from FreightForcasting.freight_features import FEATURE_COLUMNS
from sprint3.optimization.cargo_request.schemas import ForecastDistribution, ForecastQuantiles


class ForecastSource(str, Enum):
    DATABASE = "database"
    CSV = "research_csv"


class ForecastAdapterError(ValueError):
    validation_status = "invalid"


class UnsupportedForecastError(ForecastAdapterError):
    validation_status = "unsupported"


class InsufficientForecastHistoryError(ForecastAdapterError):
    validation_status = "insufficient_history"


class StaleForecastDataError(ForecastAdapterError):
    validation_status = "stale"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _feature_contract_digest() -> str:
    return hashlib.sha256("\n".join(FEATURE_COLUMNS).encode("utf-8")).hexdigest()


def _decimal(value: object, field_name: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except Exception as error:
        raise UnsupportedForecastError(f"{field_name} is not numeric.") from error
    if not number.is_finite() or number <= 0:
        raise UnsupportedForecastError(
            f"{field_name} must be finite and positive."
        )
    return number


class FrozenForecastAdapter:
    """Load the trusted model and observations once per explicit source."""

    def __init__(
        self,
        *,
        source: ForecastSource | str = ForecastSource.CSV,
        model_path: Path | str = CAPESIZE_MODEL_PATH,
        database_url: str | None = None,
    ) -> None:
        if not isinstance(source, ForecastSource):
            source = ForecastSource(source)
        self.source = source
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise ForecastAdapterError(
                f"Frozen forecast model is missing: {self.model_path}"
            )

        self.model = ForecastInference(self.model_path)
        self.model_sha256 = _digest(self.model_path)
        calibration_path = self.model_path.with_suffix(
            ".interval_calibration.json"
        )
        self.calibration_sha256 = (
            _digest(calibration_path) if calibration_path.is_file() else None
        )
        self.calibration_provenance = (
            str(calibration_path)
            if calibration_path.is_file()
            else "pooled offsets embedded in frozen model bundle"
        )
        self.feature_contract_sha256 = _feature_contract_digest()

        if source is ForecastSource.DATABASE:
            self.observations = load_freight_observations(
                require_capesize=True,
                database_url=database_url,
            )
            self.observation_source = "read-only database freight observations"
        else:
            self.observations = load_research_observations()
            self.observation_source = "checksummed research CSV freight observations"

        required_columns = {
            "assessment_date",
            "route_id",
            "vessel_class",
            "commodity",
        }
        missing = required_columns - set(self.observations.columns)
        if missing:
            raise ForecastAdapterError(
                f"Observation snapshot lacks required columns: {sorted(missing)}"
            )
        dates = pd.to_datetime(
            self.observations["assessment_date"], errors="raise"
        )
        if dates.isna().any():
            raise ForecastAdapterError("Observation snapshot contains missing dates.")
        self._observations = self.observations.assign(
            assessment_date=dates.dt.strftime("%Y-%m-%d")
        )
        self.support_matrix = frozenset(
            tuple(row)
            for row in self._observations[
                ["route_id", "vessel_class", "commodity"]
            ]
            .drop_duplicates()
            .itertuples(index=False, name=None)
        )
        if len(self.support_matrix) != 12:
            raise ForecastAdapterError(
                "Frozen model support matrix must contain exactly 12 observed scenarios."
            )
        latest = pd.to_datetime(
            self._observations["assessment_date"]
        ).max()
        earliest = pd.to_datetime(
            self._observations["assessment_date"]
        ).min()
        self.latest_observation_date = latest.date()
        self.earliest_observation_date = earliest.date()

    def predict(
        self,
        *,
        scenario: Mapping[str, object],
        as_of: date,
        horizon_days: int,
    ) -> ForecastQuantiles:
        """Backward-compatible thin adapter request."""
        distribution = self.predict_distribution(
            route_id=str(scenario["route_id"]),
            vessel_class=str(scenario["vessel_class"]),
            commodity=str(scenario["commodity"]),
            as_of_date=as_of,
            horizon_days=horizon_days,
        )
        return ForecastQuantiles(
            q10=distribution.q10_calibrated,
            q50=distribution.q50,
            q90=distribution.q90_calibrated,
        )

    def predict_distribution(
        self,
        route_id: str,
        vessel_class: str,
        commodity: str,
        as_of_date: date,
        horizon_days: int,
    ) -> ForecastDistribution:
        if not isinstance(as_of_date, date) or isinstance(as_of_date, datetime):
            raise ForecastAdapterError("as_of_date must be a date.")
        if isinstance(horizon_days, bool) or not isinstance(horizon_days, int):
            raise UnsupportedForecastError("horizon_days must be an integer.")
        if horizon_days not in {30, 60}:
            raise UnsupportedForecastError(
                "Only frozen-model horizons 30 and 60 are supported."
            )

        if route_id == "AUS-HYD-HLD" and vessel_class == "Capesize":
            raise UnsupportedForecastError(
                "Capesize Haldia forecasts are unsupported."
            )
        if route_id.startswith("Dhamra") or "DHAMRA" in route_id.upper():
            raise UnsupportedForecastError(
                "Dhamra forecast routes are unsupported."
            )

        scenario = (route_id, vessel_class, commodity)
        if scenario not in self.support_matrix:
            raise UnsupportedForecastError(
                "Unsupported route/vessel/commodity forecast tuple: "
                f"{route_id}/{vessel_class}/{commodity}"
            )

        if as_of_date > self.latest_observation_date:
            raise StaleForecastDataError(
                "Requested as-of date is beyond the latest historical observation "
                f"{self.latest_observation_date.isoformat()}."
            )
        if as_of_date < self.earliest_observation_date:
            raise InsufficientForecastHistoryError(
                "As-of date precedes the observation snapshot."
            )

        try:
            prediction = self.model.predict_history(
                self._observations, as_of_date.isoformat()
            )
        except (KeyError, ValueError) as error:
            raise InsufficientForecastHistoryError(
                f"Insufficient historical feature coverage at {as_of_date}: {error}"
            ) from error

        matching = prediction[
            prediction["route_id"].eq(route_id)
            & prediction["vessel_class"].eq(vessel_class)
            & prediction["commodity"].eq(commodity)
            & prediction["horizon"].eq(horizon_days)
        ]
        if len(matching) != 1:
            raise UnsupportedForecastError(
                "Frozen model returned no unique result for "
                f"{route_id}/{vessel_class}/{commodity} at horizon {horizon_days}."
            )
        row = matching.iloc[0]
        assessment = pd.Timestamp(row["assessment_date"]).date()
        target = pd.Timestamp(row["target_date"]).date()
        if assessment != as_of_date:
            raise ForecastAdapterError(
                "Forecast assessment date differs from the requested as-of date."
            )
        if target != as_of_date + timedelta(days=horizon_days):
            raise ForecastAdapterError(
                "Forecast target date does not match as-of plus horizon."
            )

        raw_q10 = _decimal(row["q10_raw"], "q10_raw")
        raw_q50 = _decimal(row["q50_pred"], "q50_raw")
        raw_q90 = _decimal(row["q90_raw"], "q90_raw")
        q10_cal = _decimal(row["q10_cal"], "q10_cal")
        q90_cal = _decimal(row["q90_cal"], "q90_cal")
        if not q10_cal <= raw_q50 <= q90_cal:
            raise ForecastAdapterError(
                "Calibrated forecast quantiles are not ordered."
            )

        series = self._observations[
            self._observations["route_id"].eq(route_id)
            & self._observations["vessel_class"].eq(vessel_class)
            & self._observations["commodity"].eq(commodity)
        ].copy()
        series_dates = pd.to_datetime(series["assessment_date"], errors="raise")
        latest_series = series_dates[series_dates <= pd.Timestamp(as_of_date)].max()
        latest = latest_series.date()
        if latest > as_of_date:
            raise ForecastAdapterError(
                "Future observations were visible in the forecast snapshot."
            )

        return ForecastDistribution(
            route_id=route_id,
            vessel_class=vessel_class,
            commodity=commodity,
            as_of_date=assessment,
            target_date=target,
            horizon_days=horizon_days,
            q10_raw=raw_q10,
            q50_raw=raw_q50,
            q90_raw=raw_q90,
            q10_calibrated=q10_cal,
            q50=raw_q50,
            q90_calibrated=q90_cal,
            rate_unit="USD/DMT",
            currency="USD",
            model_identifier="FreightIQ frozen Capesize-inclusive quantile LightGBM",
            model_sha256=self.model_sha256,
            calibration_provenance=self.calibration_provenance,
            calibration_sha256=self.calibration_sha256,
            observation_source=self.observation_source,
            data_classification="synthetic",
            latest_observation_date=latest,
            validation_status="valid",
            feature_contract_sha256=self.feature_contract_sha256,
        )


class ForecastAdapter(Protocol):
    def predict_distribution(
        self,
        route_id: str,
        vessel_class: str,
        commodity: str,
        as_of_date: date,
        horizon_days: int,
    ) -> ForecastDistribution: ...
