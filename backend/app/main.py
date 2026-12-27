"""Shared FastAPI composition root. Run from the repository root."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api.routes.optimization import router as optimization_router
from .api.routes.forecast import router as forecast_router
from .api.routes.health import router as health_router
from .api.routes.overview import router as overview_router
from .api.routes.research import router as research_router
from .database.freight_repository import FreightDataError


def create_app() -> FastAPI:
    application = FastAPI(
        title="FreightIQ API",
        version="0.1.0",
        description="Read-only synthetic historical benchmark analytics. Forecasting and optimization are not integrated.",
    )
    application.include_router(health_router, prefix="/api")
    application.include_router(overview_router)
    application.include_router(forecast_router)
    application.include_router(optimization_router)
    application.include_router(research_router)

    @application.exception_handler(FreightDataError)
    async def freight_error(_request: Request, error: FreightDataError):
        return JSONResponse(
            status_code=error.status_code,
            content={"detail": {"code": error.code, "message": error.message}},
            headers={"Cache-Control": "no-store"},
        )

    return application


app = create_app()
