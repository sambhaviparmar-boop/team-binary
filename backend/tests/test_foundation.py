"""Validate shared API boundaries without database or model access."""

from fastapi.testclient import TestClient

from backend.app.main import create_app


def test_liveness_does_not_claim_data_or_operational_readiness():
    with TestClient(create_app()) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "service": "freightiq-api",
            "data_status": "not_connected",
            "operational_ready": False,
        }


def test_openapi_documents_the_foundation_and_read_only_overview_routes():
    with TestClient(create_app()) as client:
        response = client.get("/openapi.json")
        assert response.status_code == 200
        schema = response.json()
        assert set(schema["paths"]) == {
            "/api/health", "/api/v1/dashboard/overview",
            "/api/v1/dashboard/overview/filters", "/api/v1/dashboard/overview/trends",
            "/api/v1/dashboard/overview/forecasts",
            "/api/v1/dashboard/overview/optimization",
            "/api/v1/dashboard/overview/sources", "/api/v1/dashboard/overview/research",
            "/api/v1/dashboard/overview/research/observations", "/api/v1/dashboard/overview/research/coverage",
            "/api/v1/dashboard/overview/research/forecasts", "/api/v1/dashboard/overview/research/health",
        }
        assert schema["components"]["schemas"]["HealthResponse"]["properties"]["operational_ready"]["const"] is False
        assert client.get("/docs").status_code == 200


def test_no_dashboard_writes_or_unimplemented_data_routes():
    with TestClient(create_app()) as client:
        assert client.post("/api/health").status_code == 405
        assert client.get("/api/executive-overview").status_code == 404
