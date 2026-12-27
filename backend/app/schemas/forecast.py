"""Typed read-only historical forecast contracts. No model retraining or operational admission."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _coerce_horizon(value):
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return value


class ForecastQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["postgresql", "research_csv"] = "postgresql"
    horizon_days: Annotated[Literal[30, 60], BeforeValidator(_coerce_horizon)] = 30
    origin: date | None = None
    route_id: str | None = Field(default=None, min_length=1, max_length=80)
    vessel_class: str | None = Field(default=None, min_length=1, max_length=40)
    commodity: str | None = Field(default=None, min_length=1, max_length=40)


class ScenarioForecast(BaseModel):
    forecast_id: str
    route_id: str
    origin_port: str
    destination_port: str
    vessel_class: str
    commodity: str
    horizon_days: Literal[30, 60]
    forecast_origin: date
    observation_cutoff: date
    target_date: date
    q10: float
    q50: float
    q90: float
    raw_quantile_crossing: bool
    rate_unit: Literal["USD/DMT"] = "USD/DMT"


class EvaluationMetric(BaseModel):
    status: Literal["verified", "unavailable"] = "verified"
    period: str | None = None
    calibration_method: str | None = None
    segment: str | None = None
    segment_value: str | None = None
    horizon_days: Literal[30, 60] | None = None
    sample_count: int | None = None
    q50_mape_pct: float | None = None
    empirical_coverage_pct: float | None = None
    interval_width_usd_dmt: float | None = None
    mape_definition: str | None = None
    scope_note: str


class ForecastProvenance(BaseModel):
    source: Literal["postgresql", "research_csv"]
    mode: Literal["on_demand_historical_inference"] = "on_demand_historical_inference"
    classification: Literal["HISTORICAL_SYNTHETIC_BENCHMARK"] = "HISTORICAL_SYNTHETIC_BENCHMARK"
    rate_unit: Literal["USD/DMT"] = "USD/DMT"
    operational_ready: Literal[False] = False
    read_at_utc: datetime
    model_version: str
    model_checksum: str
    calibration_checksum: str
    input_snapshot_checksum: str
    stale: bool
    historical_age_days: int
    warnings: list[str]


class ForecastOverviewResponse(BaseModel):
    provenance: ForecastProvenance
    filters: ForecastQuery
    forecast_origin: date | None = None
    observation_cutoff: date | None = None
    target_date: date | None = None
    forecasts: list[ScenarioForecast] = Field(default_factory=list)
    evaluation: EvaluationMetric
    status: Literal["ready", "empty", "unavailable"] = "ready"
