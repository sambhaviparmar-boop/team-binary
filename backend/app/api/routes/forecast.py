"""Read-only on-demand historical LightGBM forecast endpoint for Dashboard 1."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from backend.app.schemas.forecast import ForecastOverviewResponse, ForecastQuery
from backend.app.services.forecast import ForecastService

router = APIRouter(prefix="/api/v1/dashboard/overview", tags=["executive forecasts"])


def get_forecast_service() -> ForecastService:
    return ForecastService()


@router.get("/forecasts", response_model=ForecastOverviewResponse)
def forecasts(
    query: Annotated[ForecastQuery, Query()],
    response: Response,
    service: Annotated[ForecastService, Depends(get_forecast_service)],
):
    response.headers["Cache-Control"] = "no-store"
    return service.forecasts(query)
