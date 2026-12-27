"""Thin, process-local wrapper around the existing frozen Sprint 3 adapter."""

from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
import sys
from threading import Lock
from uuid import uuid4

from app.schemas.forecast import (
    ForecastCapabilities,
    ForecastRequest,
    ForecastResponse,
    ForecastScenario,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))


class ForecastServiceUnavailable(RuntimeError):
    """The trusted frozen research forecast service could not be loaded."""


class ForecastService:
    def __init__(self) -> None:
        from sprint3.optimization.freight_forecasting.forecast_adapter import (
            ForecastAdapterError,
            FrozenForecastAdapter,
            InsufficientForecastHistoryError,
            StaleForecastDataError,
            UnsupportedForecastError,
            ForecastSource,
        )

        self._adapter = FrozenForecastAdapter(source=ForecastSource.CSV)
        self._prediction_lock = Lock()
        self._adapter_error_types = (
            ForecastAdapterError,
            InsufficientForecastHistoryError,
            StaleForecastDataError,
            UnsupportedForecastError,
        )
        self._insufficient_history_error = InsufficientForecastHistoryError
        self._stale_data_error = StaleForecastDataError
        self._unsupported_error = UnsupportedForecastError

    def capabilities(self) -> ForecastCapabilities:
        adapter = self._adapter
        scenarios = [
            ForecastScenario(route_id=route, vessel_class=vessel, commodity=commodity)
            for route, vessel, commodity in sorted(adapter.support_matrix)
        ]
        return ForecastCapabilities(
            forecast_service_available=True,
            supported_scenarios=scenarios,
            supported_horizons=[30, 60],
            earliest_observation_date=adapter.earliest_observation_date,
            latest_observation_date=adapter.latest_observation_date,
            model_identifier="FreightIQ frozen Capesize-inclusive quantile LightGBM",
            model_sha256=adapter.model_sha256,
            calibration_sha256=adapter.calibration_sha256,
            feature_contract_sha256=adapter.feature_contract_sha256,
            data_source_classification="synthetic",
            observation_source="checksummed research CSV freight observations",
        )

    def predict(self, request: ForecastRequest) -> ForecastResponse:
        adapter = self._adapter
        if request.horizon_days not in (30, 60):
            raise UnsupportedForecastRequest("Choose a supported 30-day or 60-day horizon.")
        scenario = (request.route_id, request.vessel_class, request.commodity)
        if scenario not in adapter.support_matrix:
            raise UnsupportedForecastRequest("Choose a supported route, vessel class, and commodity combination.")

        try:
            with self._prediction_lock:
                distribution = adapter.predict_distribution(
                    route_id=request.route_id,
                    vessel_class=request.vessel_class,
                    commodity=request.commodity,
                    as_of_date=request.as_of_date,
                    horizon_days=request.horizon_days,
                )
        except Exception as error:
            if isinstance(error, self._insufficient_history_error):
                raise ForecastRequestError("insufficient_history", str(error), 422) from None
            if isinstance(error, self._stale_data_error):
                raise ForecastRequestError("stale_data", str(error), 409) from None
            if isinstance(error, self._unsupported_error):
                raise UnsupportedForecastRequest("The requested scenario or horizon is not supported.") from None
            if isinstance(error, self._adapter_error_types[0]):
                raise ForecastRequestError("forecast_unavailable", "The forecast could not be produced for this request.", 503) from None
            raise ForecastRequestError("forecast_failed", "Forecast processing failed.", 500) from None

        return ForecastResponse(
            request_id=str(uuid4()),
            route_id=distribution.route_id,
            vessel_class=distribution.vessel_class,
            commodity=distribution.commodity,
            as_of_date=distribution.as_of_date,
            target_date=distribution.target_date,
            horizon_days=distribution.horizon_days,
            q10_raw=distribution.q10_raw,
            q50_raw=distribution.q50_raw,
            q90_raw=distribution.q90_raw,
            q10_calibrated=distribution.q10_calibrated,
            q50=distribution.q50,
            q90_calibrated=distribution.q90_calibrated,
            prediction_interval_width=distribution.q90_calibrated - distribution.q10_calibrated,
            currency=distribution.currency,
            rate_unit=distribution.rate_unit,
            model_identifier=distribution.model_identifier,
            model_sha256=distribution.model_sha256,
            calibration_provenance=Path(distribution.calibration_provenance).name,
            calibration_sha256=distribution.calibration_sha256,
            feature_contract_sha256=distribution.feature_contract_sha256,
            observation_source=distribution.observation_source,
            latest_observation_date=distribution.latest_observation_date,
            data_classification=distribution.data_classification,
            validation_status="valid",
            generated_at=datetime.now(timezone.utc),
        )


class ForecastRequestError(ValueError):
    def __init__(self, code: str, message: str, status_code: int) -> None:
        self.code = code
        self.status_code = status_code
        super().__init__(message)


class UnsupportedForecastRequest(ForecastRequestError):
    def __init__(self, message: str) -> None:
        super().__init__("unsupported_forecast", message, 422)


_service_lock = Lock()


@lru_cache(maxsize=1)
def get_forecast_service() -> ForecastService:
    """Construct one trusted adapter per process; never accept a user model path."""
    with _service_lock:
        try:
            return ForecastService()
        except Exception:
            raise ForecastServiceUnavailable("The frozen research forecast service is unavailable.") from None
