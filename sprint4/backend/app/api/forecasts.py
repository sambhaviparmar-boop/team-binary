from datetime import date
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Query

from app.schemas.forecast import ForecastCapabilities, ForecastRequest, ForecastResponse, ForecastRunsResponse
from app.services.forecast_service import get_forecast_service
from app.services.forecast_history import ForecastHistoryUnavailable, IdempotencyConflict, get_forecast_history_repository
from app.services.forecast_service import ForecastRequestError


router = APIRouter(prefix="/forecasts", tags=["forecasts"])


@router.get("/capabilities", response_model=ForecastCapabilities)
def capabilities() -> ForecastCapabilities:
    """Return support and provenance from the loaded frozen research adapter."""
    return get_forecast_service().capabilities()


@router.post("", response_model=ForecastResponse)
def forecast(
    request: ForecastRequest,
    idempotency_key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None,
) -> ForecastResponse:
    """Generate from the trusted adapter, then save without making storage availability fatal."""
    result = get_forecast_service().predict(request)
    key = idempotency_key or uuid4()
    result = result.model_copy(update={"idempotency_key": key})
    repository = get_forecast_history_repository()
    if repository is None:
        return result.model_copy(update={"persistence_status": "unsaved", "persistence_error": "Forecast history is not configured."})
    try:
        return repository.save(result, key)
    except IdempotencyConflict as error:
        raise ForecastRequestError("idempotency_conflict", str(error), 409) from None
    except ForecastHistoryUnavailable:
        return result.model_copy(update={
            "persistence_status": "unsaved",
            "persistence_error": "Forecast generated, but permanent history is unavailable. Retry with the same idempotency key.",
        })


@router.get("/runs", response_model=ForecastRunsResponse)
def forecast_runs(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    route_id: Annotated[str | None, Query(max_length=64)] = None,
    vessel_class: Annotated[str | None, Query(max_length=32)] = None,
    commodity: Annotated[str | None, Query(max_length=64)] = None,
    horizon_days: Annotated[int | None, Query()] = None,
    origin_date: date | None = None,
    generated_from: date | None = None,
    generated_to: date | None = None,
) -> ForecastRunsResponse:
    repository = get_forecast_history_repository()
    if repository is None:
        raise ForecastHistoryUnavailable("Forecast history is not configured.")
    if horizon_days is not None and horizon_days not in (30, 60):
        raise ForecastRequestError("invalid_horizon", "Choose a supported 30-day or 60-day horizon.", 422)
    if generated_from and generated_to and generated_from > generated_to:
        raise ForecastRequestError("invalid_date_range", "Generation start date must not be after generation end date.", 422)
    items, total = repository.list(
        limit=limit, offset=offset, route_id=route_id, vessel_class=vessel_class,
        commodity=commodity, horizon_days=horizon_days, origin_date=origin_date,
        generated_from=generated_from, generated_to=generated_to,
    )
    return ForecastRunsResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/runs/{forecast_id}", response_model=ForecastResponse)
def forecast_run(forecast_id: UUID) -> ForecastResponse:
    repository = get_forecast_history_repository()
    if repository is None:
        raise ForecastHistoryUnavailable("Forecast history is not configured.")
    result = repository.get(forecast_id)
    if result is None:
        raise ForecastRequestError("forecast_not_found", "Saved forecast was not found.", 404)
    return result
