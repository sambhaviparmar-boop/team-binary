"""Application liveness only; no data, model or database readiness claim."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: Literal["freightiq-api"] = "freightiq-api"
    data_status: Literal["not_connected"] = "not_connected"
    operational_ready: Literal[False] = False


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse()
