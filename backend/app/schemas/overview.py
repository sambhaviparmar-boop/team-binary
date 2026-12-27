"""Typed historical benchmark transport. No forecast or optimizer payloads."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OverviewQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["postgresql", "research_csv"] = "postgresql"
    start_date: date | None = None
    end_date: date | None = None
    route_id: str | None = Field(default=None, min_length=1, max_length=80)
    vessel_class: str | None = Field(default=None, min_length=1, max_length=40)
    commodity: str | None = Field(default=None, min_length=1, max_length=40)
    granularity: Literal["day", "week", "month"] = "month"

    @model_validator(mode="after")
    def ordered_dates(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        return self


class Scenario(BaseModel):
    route_id: str
    origin_port: str
    destination_port: str
    vessel_class: str
    commodity: str


class Provenance(BaseModel):
    source: Literal["postgresql", "research_csv"]
    classification: Literal["HISTORICAL_SYNTHETIC_BENCHMARK"] = "HISTORICAL_SYNTHETIC_BENCHMARK"
    rate_unit: Literal["USD/DMT"] = "USD/DMT"
    operational_ready: Literal[False] = False
    read_at_utc: datetime
    dataset_revision: str
    dataset_observation_count: int
    dataset_series_count: int
    coverage_start: date
    coverage_end: date
    benchmark_matches_documented: bool
    historical_age_days: int
    stale: bool
    stale_after_days: int = 30
    warnings: list[str]


class HistoricalKpis(BaseModel):
    average_freight_rate: float | None
    historical_observation_count: int
    distinct_route_count: int
    supported_series_count: int
    vessel_classes: list[str]
    commodities: list[str]
    earliest_observation_date: date | None
    latest_observation_date: date | None


class OverviewResponse(BaseModel):
    schema_version: Literal["overview-v1"] = "overview-v1"
    filters: OverviewQuery
    provenance: Provenance
    kpis: HistoricalKpis
    selected_scenarios: list[Scenario]
    status: Literal["ready", "empty"]
    forecasting_status: Literal["not_integrated"] = "not_integrated"
    optimization_status: Literal["not_integrated"] = "not_integrated"


class FilterOptionsResponse(BaseModel):
    provenance: Provenance
    scenarios: list[Scenario]
    routes: list[dict[str, str]]
    vessel_classes: list[str]
    commodities: list[str]


class TrendPoint(BaseModel):
    bdi_proxy: float | None = None
    bpi_proxy: float | None = None
    date: date
    average_freight_rate: float
    observation_count: int


class Cohort(Scenario):
    cargo_tonnes: float | None
    start: date
    end: date
    observation_count: int
    average_rate: float
    minimum: float
    maximum: float
    dates_key: str


class TrendsResponse(BaseModel):
    cohorts: list[Cohort] = Field(default_factory=list)
    provenance: Provenance
    filters: OverviewQuery
    aggregation: Literal["arithmetic_mean_of_observations"] = "arithmetic_mean_of_observations"
    points: list[TrendPoint]
    status: Literal["ready", "empty"]
