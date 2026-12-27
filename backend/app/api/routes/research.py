"""Additive, explicitly isolated research viewing routes for Dashboard 1."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from backend.app.database.research_repository import research_root
from backend.app.database.freight_repository import read_only_dsn
from backend.app.schemas.research import OverviewSources, ResearchOverview, ResearchQuery
from backend.app.services.research import ResearchService

router = APIRouter(prefix="/api/v1/dashboard/overview", tags=["executive research"])


def get_research_service():
    return ResearchService()


@router.get("/sources", response_model=OverviewSources)
def sources(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        read_only_dsn()
        historical_status = "configured"
    except Exception:
        historical_status = "not_configured"
    return {"sources": [
        {"id": "postgresql", "label": "Historical Database", "classification": "HISTORICAL_SYNTHETIC_BENCHMARK", "configuration_status": historical_status},
        {"id": "research_csv", "label": "Historical Research CSV", "classification": "HISTORICAL_SYNTHETIC_BENCHMARK", "configuration_status": "bundled"},
        {"id": "rolling_research", "label": "Latest Research Data", "classification": "RESEARCH_ONLY_UNAPPROVED_SIMULATION", "configuration_status": "configured" if research_root() else "not_configured"},
    ]}


@router.get("/research", response_model=ResearchOverview)
@router.get("/research/observations", response_model=ResearchOverview)
@router.get("/research/coverage", response_model=ResearchOverview)
@router.get("/research/forecasts", response_model=ResearchOverview)
@router.get("/research/health", response_model=ResearchOverview)
def research(query: Annotated[ResearchQuery, Query()], response: Response,
             service: Annotated[ResearchService, Depends(get_research_service)]):
    response.headers["Cache-Control"] = "no-store"
    return service.overview(query)
