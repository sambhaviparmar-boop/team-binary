"""Explicit research-only optimization execution."""
from fastapi import APIRouter, Depends, Response
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.routing import APIRoute


class OptimizationRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def no_store_validation(request):
            try:
                return await handler(request)
            except RequestValidationError as error:
                response = await request_validation_exception_handler(request, error)
                response.headers["Cache-Control"] = "no-store"
                return response

        return no_store_validation

from backend.app.schemas.optimization import OptimizationRequest, OptimizationResponse
from backend.app.services.optimization import OptimizationService

router = APIRouter(prefix="/api/v1/dashboard/overview", tags=["research optimization"], route_class=OptimizationRoute)

def get_optimization_service():
    return OptimizationService()

@router.post("/optimization", response_model=OptimizationResponse)
def optimize(query: OptimizationRequest, response: Response,
             service: OptimizationService = Depends(get_optimization_service)):
    response.headers["Cache-Control"] = "no-store"
    return service.optimize(query)
