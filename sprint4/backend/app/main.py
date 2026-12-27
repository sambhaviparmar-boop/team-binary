from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.forecasts import router as forecasts_router
from app.api.history import router as history_router
from app.api.metrics import router as metrics_router
from app.api.health import router as health_router
from app.core.config import get_settings
from app.services.forecast_service import ForecastRequestError, ForecastServiceUnavailable
from app.services.history_service import HistoricalDataError
from app.services.metrics_service import MetricsUnavailable
from app.services.forecast_history import ForecastHistoryUnavailable

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Sprint 4 application foundation. Health reports API-process availability only.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Accept", "Content-Type", "Idempotency-Key"],
)
app.include_router(health_router, prefix=settings.api_prefix)
app.include_router(forecasts_router, prefix=settings.api_prefix)
app.include_router(history_router, prefix=settings.api_prefix)
app.include_router(metrics_router, prefix=settings.api_prefix)


@app.exception_handler(RequestValidationError)
async def invalid_request_handler(_, __: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "invalid_input", "message": "Request fields are invalid."}},
    )


@app.exception_handler(ForecastRequestError)
async def forecast_request_error_handler(_, error: ForecastRequestError) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code,
        content={"error": {"code": error.code, "message": str(error)}},
    )


@app.exception_handler(ForecastServiceUnavailable)
async def forecast_unavailable_handler(_, __: ForecastServiceUnavailable) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"error": {"code": "model_unavailable", "message": "The frozen research forecast service is unavailable."}},
    )


@app.exception_handler(HistoricalDataError)
async def historical_data_error_handler(_, error: HistoricalDataError) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code,
        content={"error": {"code": error.code, "message": str(error)}},
    )


@app.exception_handler(MetricsUnavailable)
async def metrics_unavailable_handler(_, __: MetricsUnavailable) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"error": {"code": "evaluation_metrics_unavailable", "message": "Frozen historical evaluation metrics are unavailable."}},
    )


@app.exception_handler(ForecastHistoryUnavailable)
async def forecast_history_unavailable_handler(_, __: ForecastHistoryUnavailable) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"error": {"code": "forecast_history_unavailable", "message": "Permanent forecast history is unavailable."}},
    )
