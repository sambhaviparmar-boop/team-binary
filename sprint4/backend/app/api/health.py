from fastapi import APIRouter

from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Check API process health")
def health() -> HealthResponse:
    """Confirm the API process responds; dependency health is intentionally not implied."""
    return HealthResponse(status="ok", service="freightiq-api", version="0.1.0")
