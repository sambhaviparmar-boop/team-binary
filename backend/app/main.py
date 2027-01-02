import os

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.routes.vessel_optimization import handle_request_validation, router

app = FastAPI(title="FreightIQ API")
app.add_exception_handler(RequestValidationError, handle_request_validation)
app.include_router(router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        os.getenv("FREIGHTIQ_FRONTEND_ORIGIN", "http://localhost:5173"),
    ],
    allow_methods=["GET", "POST"],
)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
