from datetime import date, datetime, timedelta
from decimal import Decimal
from math import isfinite
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator


class ForecastScenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_id: str
    vessel_class: str
    commodity: str


class ForecastCapabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    forecast_service_available: Literal[True]
    supported_scenarios: list[ForecastScenario]
    supported_horizons: list[Literal[30, 60]]
    earliest_observation_date: date
    latest_observation_date: date
    model_identifier: str
    model_sha256: str
    calibration_sha256: str | None
    feature_contract_sha256: str
    data_source_classification: str
    observation_source: str


class ForecastRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_id: StrictStr = Field(min_length=1, max_length=64)
    vessel_class: StrictStr = Field(min_length=1, max_length=32)
    commodity: StrictStr = Field(min_length=1, max_length=64)
    as_of_date: date
    horizon_days: StrictInt


class ForecastResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    route_id: str
    vessel_class: str
    commodity: str
    as_of_date: date
    target_date: date
    horizon_days: int
    q10_raw: Decimal
    q50_raw: Decimal
    q90_raw: Decimal
    q10_calibrated: Decimal
    q50: Decimal
    q90_calibrated: Decimal
    prediction_interval_width: Decimal
    currency: Literal["USD"]
    rate_unit: Literal["USD/DMT"]
    model_identifier: str
    model_sha256: str
    calibration_provenance: str
    calibration_sha256: str | None
    feature_contract_sha256: str
    observation_source: str
    latest_observation_date: date
    data_classification: str
    validation_status: Literal["valid"]
    generated_at: datetime
    idempotency_key: UUID | None = None
    persistence_status: Literal["saved", "unsaved"] = "unsaved"
    persistence_error: str | None = None

    @model_validator(mode="after")
    def validate_forecast_contract(self) -> "ForecastResponse":
        if self.horizon_days not in (30, 60) or self.target_date != self.as_of_date + timedelta(days=self.horizon_days):
            raise ValueError("Forecast target must match an approved horizon from the forecast origin.")
        if self.latest_observation_date > self.as_of_date:
            raise ValueError("Forecast feature cutoff cannot be after the forecast origin.")
        quantiles = (self.q10_raw, self.q50_raw, self.q90_raw, self.q10_calibrated, self.q50, self.q90_calibrated)
        if any(not value.is_finite() or value <= 0 for value in quantiles):
            raise ValueError("Forecast rates must be positive finite values.")
        if not (self.q10_raw <= self.q50_raw <= self.q90_raw and self.q10_calibrated <= self.q50 <= self.q90_calibrated):
            raise ValueError("Forecast quantiles must be ordered.")
        return self


class ForecastRunsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ForecastResponse]
    total: int
    limit: int
    offset: int


class ForecastErrorDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str


class ForecastErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: ForecastErrorDetail
