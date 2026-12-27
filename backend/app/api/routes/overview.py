"""Read-only executive overview HTTP endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from backend.app.schemas.overview import FilterOptionsResponse, OverviewQuery, OverviewResponse, TrendsResponse
from backend.app.services.overview import OverviewService

router = APIRouter(prefix="/api/v1/dashboard/overview", tags=["executive overview"])


def get_overview_service() -> OverviewService:
    return OverviewService()


@router.get("", response_model=OverviewResponse)
def overview(query: Annotated[OverviewQuery, Query()], response: Response,
             service: Annotated[OverviewService, Depends(get_overview_service)]):
    response.headers["Cache-Control"] = "no-store"
    return service.overview(query)


@router.get("/filters", response_model=FilterOptionsResponse)
def filters(query: Annotated[OverviewQuery, Query()], response: Response,
            service: Annotated[OverviewService, Depends(get_overview_service)]):
    response.headers["Cache-Control"] = "no-store"
    return service.filters(query)


@router.get("/trends", response_model=TrendsResponse)
def trends(query: Annotated[OverviewQuery, Query()], response: Response,
           service: Annotated[OverviewService, Depends(get_overview_service)]):
    response.headers["Cache-Control"] = "no-store"
    return service.trends(query)
