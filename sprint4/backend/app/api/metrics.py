from typing import Literal

from fastapi import APIRouter, Query

from app.schemas.metrics import ForecastMetricsResponse
from app.services.metrics_service import get_metrics_service


router = APIRouter(prefix="/forecasts", tags=["forecast evaluation"])


@router.get("/metrics", response_model=ForecastMetricsResponse)
def historical_metrics(
    segment: Literal["all", "capesize", "non_capesize"] = Query(default="all"),
) -> ForecastMetricsResponse:
    """Expose historical test-split metrics from the checked-in frozen evaluation artifact."""
    return get_metrics_service().get(segment)
