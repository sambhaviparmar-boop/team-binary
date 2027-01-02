import logging

from fastapi import APIRouter, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.app.schemas.vessel_optimization import VesselOptimizationRequest
from backend.app.services.vessel_optimization import get_catalog, optimize_vessel
from sprint3.optimization.cargo_request.schemas import ConfigurationError
from sprint3.optimization.optimization.solver import ScipUnavailableError

router = APIRouter(prefix="/api/v1/vessel-optimization", tags=["Vessel optimization"])
logger = logging.getLogger(__name__)


def error_response(
    http_status: int, request_id: str, status: str, errors: list[dict[str, str]]
) -> JSONResponse:
    return JSONResponse(
        status_code=http_status,
        content={
            "schema_version": "sprint3-error-v1",
            "request_id": request_id,
            "status": status,
            "errors": errors,
        },
    )


async def handle_request_validation(request: Request, error: RequestValidationError) -> JSONResponse:
    if request.scope.get("endpoint") is not optimize:
        return await request_validation_exception_handler(request, error)

    request_id = error.body.get("request_id") if isinstance(error.body, dict) else None
    errors = []
    unsupported = False
    for issue in error.errors():
        location = issue["loc"]
        field = ".".join(str(part) for part in location if part != "body") or "body"
        message = issue["msg"]
        if issue["type"] == "extra_forbidden":
            message = "This input is unsupported by the current optimization workflow."
            unsupported = True
        elif location[:2] == ("body", "planning") and issue["type"] == "literal_error":
            message = f"Unsupported fixture ID. {message}"
            unsupported = True
        elif field == "cargo.moisture_percent" and issue["type"] == "missing":
            message = "Moisture is required because vessel intake uses WMT and freight uses DMT."
        errors.append({"field": field, "message": message})

    return error_response(
        422, request_id.strip() if isinstance(request_id, str) else "",
        "unsupported" if unsupported else "error", errors,
    )


@router.get("/catalog")
def catalog():
    try:
        return get_catalog()
    except ConfigurationError:
        return error_response(503, "", "error", [{"message": "The fixture catalog is unavailable."}])


@router.post(
    "/optimize",
    summary="Optimize a supported synthetic fixture",
    responses={
        422: {"description": "Invalid input or unsupported planning option"},
        500: {"description": "Optimization or independent verification failed"},
        503: {"description": "SCIP solver unavailable"},
    },
)
def optimize(request: VesselOptimizationRequest):
    try:
        return optimize_vessel(request)
    except ScipUnavailableError:
        return error_response(
            503, request.request_id, "error", [{"message": "The SCIP solver is unavailable."}]
        )
    except Exception:
        logger.exception("Vessel optimization failed")
        return error_response(
            500, request.request_id, "error",
            [{"message": "The optimization could not be completed or independently verified."}],
        )
