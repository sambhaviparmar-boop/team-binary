from datetime import date
from typing import Literal

from fastapi import APIRouter, Query

from app.schemas.history import HistoricalObservationQuery, HistoricalObservationsResponse
from app.services.history_service import MAX_OBSERVATIONS, get_historical_data_service


router = APIRouter(prefix="/forecasts", tags=["historical observations"])


@router.get("/history", response_model=HistoricalObservationsResponse)
def historical_observations(
    route_id: str = Query(min_length=1, max_length=64),
    vessel_class: str = Query(min_length=1, max_length=32),
    commodity: str = Query(min_length=1, max_length=64),
    start_date: date = Query(...),
    end_date: date = Query(...),
    source: Literal["research_csv", "database"] = "research_csv",
) -> HistoricalObservationsResponse:
    request = HistoricalObservationQuery(
        route_id=route_id,
        vessel_class=vessel_class,
        commodity=commodity,
        start_date=start_date,
        end_date=end_date,
        source=source,
    )
    response = get_historical_data_service().query(request)
    if response.observation_count > MAX_OBSERVATIONS:
        raise RuntimeError("Historical response limit was exceeded.")
    return response
