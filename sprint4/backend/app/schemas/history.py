from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictStr


class HistoricalObservationQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_id: StrictStr = Field(min_length=1, max_length=64)
    vessel_class: StrictStr = Field(min_length=1, max_length=32)
    commodity: StrictStr = Field(min_length=1, max_length=64)
    start_date: date
    end_date: date
    source: Literal["research_csv", "database"] = "research_csv"


class HistoricalObservationPoint(BaseModel):
    assessment_date: date
    freight_rate: float
    currency: Literal["USD"] = "USD"
    rate_unit: Literal["USD/DMT"] = "USD/DMT"
    source_identity: str
    data_classification: str


class HistoricalObservationsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_id: str
    vessel_class: str
    commodity: str
    requested_start_date: date
    requested_end_date: date
    available_start_date: date
    available_end_date: date
    observation_count: int
    observations: list[HistoricalObservationPoint]
    assessment_date: date
    currency: Literal["USD"] = "USD"
    rate_unit: Literal["USD/DMT"] = "USD/DMT"
    source: Literal["research_csv", "database"]
    source_identity: list[str]
    data_classification: str
    index_classification: str
    latest_available_observation_date: date
    assessed_at: datetime
    freshness: Literal["historical_snapshot"] = "historical_snapshot"
