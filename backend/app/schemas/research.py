"""Typed, additive research viewing contracts. No operational admission."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class ResearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision_cutoff: AwareDatetime | None = None
    start_date: date | None = None
    end_date: date | None = None
    route_id: str | None = Field(default=None, min_length=1, max_length=100)
    vessel_class: str | None = Field(default=None, min_length=1, max_length=100)
    commodity: str | None = Field(default=None, min_length=1, max_length=100)
    horizon_days: Literal[30, 60] = 30
    origin: date | None = None

    @model_validator(mode="after")
    def validate_cutoff(self):
        now = datetime.now(timezone.utc)
        if self.decision_cutoff and self.decision_cutoff > now:
            raise ValueError("Future decision cutoffs are unavailable.")
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date.")
        if self.origin and self.origin != (self.decision_cutoff or now).astimezone(ZoneInfo("Asia/Kolkata")).date():
            raise ValueError("An explicit origin must match the project-local decision day.")
        return self


class ResearchScenario(BaseModel):
    route_id: str
    vessel_class: str
    commodity: str
    origin_port: str
    destination_port: str


class ResearchObservation(ResearchScenario):
    assessment_date: date
    rate: Decimal
    available_at: datetime


class ResearchTrend(BaseModel):
    date: date
    average_rate: float
    observation_count: int


class ResearchForecast(ResearchScenario):
    forecast_id: str
    forecast_origin: date
    observation_cutoff: date
    target_date: date
    horizon_days: Literal[30, 60]
    q10: Decimal
    q50: Decimal
    q90: Decimal
    available_at: datetime
    generated_at_utc: datetime
    eligibility_cutoff: datetime
    current_planning_eligible: bool
    availability_basis: str
    manifest_sha256: str
    model_version: str
    model_checksum: str
    calibration_checksum: str
    input_snapshot_checksum: str
    execution_kind: str
    projection_verified: bool


class ResearchCoverage(BaseModel):
    start: date | None = None
    end: date | None = None
    observation_count: int = 0
    selected_observation_count: int = 0
    supported_series_count: int = 0
    route_count: int = 0


class ResearchScheduler(BaseModel):
    name: str
    configured_local_time: str
    timezone: str = "Asia/Kolkata"
    status: Literal["running", "not_running", "unknown"] = "unknown"
    checked_at: datetime | None = None
    next_execution: datetime | None = None


class ResearchPipeline(BaseModel):
    checked_at: datetime | None = None
    state: str = "UNAVAILABLE"
    database_connectivity: str = "unverified"
    last_successful_synchronization: datetime | None = None
    latest_synchronized_observation_date: date | None = None
    latest_archived_forecast_origin: date | None = None
    latest_publication_origin: date | None = None
    latest_publication_available_at: datetime | None = None
    latest_successful_publication_run: datetime | None = None
    missed_publication_days: int | None = None
    missing_observation_count: int | None = None
    missing_forecast_count: int | None = None
    schedulers: list[ResearchScheduler] = Field(default_factory=list)


class ResearchOverview(BaseModel):
    source: Literal["rolling_research"] = "rolling_research"
    classification: Literal["RESEARCH_ONLY_UNAPPROVED_SIMULATION"] = "RESEARCH_ONLY_UNAPPROVED_SIMULATION"
    operational_ready: Literal[False] = False
    rate_unit: Literal["USD/DMT"] = "USD/DMT"
    status: Literal["ready", "empty", "unavailable"] = "unavailable"
    integrity: Literal["verified", "failed", "unavailable"] = "unavailable"
    read_at_utc: datetime
    decision_cutoff: datetime
    revision: str | None = None
    manifest_sha256: str | None = None
    stale: bool = True
    latest_observation_date: date | None = None
    latest_freight_rate: float | None = None
    latest_rate_method: str = "Arithmetic mean across selected scenarios on the latest available observation date."
    coverage: ResearchCoverage = Field(default_factory=ResearchCoverage)
    scenarios: list[ResearchScenario] = Field(default_factory=list)
    selected_scenarios: list[ResearchScenario] = Field(default_factory=list)
    observations: list[ResearchObservation] = Field(default_factory=list)
    trend: list[ResearchTrend] = Field(default_factory=list)
    forecasts: list[ResearchForecast] = Field(default_factory=list)
    forecast_status: str = "unavailable"
    pipeline: ResearchPipeline = Field(default_factory=ResearchPipeline)
    warnings: list[str] = Field(default_factory=list)


class OverviewSource(BaseModel):
    id: Literal["postgresql", "research_csv", "rolling_research"]
    label: str
    classification: str
    configuration_status: Literal["configured", "not_configured", "bundled"]


class OverviewSources(BaseModel):
    sources: list[OverviewSource]
    automatic_fallback: Literal[False] = False
