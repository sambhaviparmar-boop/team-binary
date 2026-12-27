from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict


class ForecastHorizonMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    horizon_days: Literal[30, 60]
    rows: int
    q10_pinball: float
    q50_pinball: float
    q90_pinball: float
    q50_mae: float
    q50_rmse: float
    q50_mape: float
    interval_coverage: float
    interval_width: float


class ForecastMetricsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_identifier: str
    model_segment: Literal["all", "capesize", "non_capesize"]
    evaluation_split: str
    evaluation_start_date: date
    evaluation_end_date: date
    source_artifact: str
    data_classification: Literal["synthetic"]
    rate_unit: Literal["USD/DMT"]
    metrics: list[ForecastHorizonMetrics]
