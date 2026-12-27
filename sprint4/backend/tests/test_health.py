from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_reports_only_api_process_status() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "freightiq-api",
        "version": "0.1.0",
    }
    assert "database" not in response.json()
    assert "model" not in response.json()
    assert "optimization" not in response.json()


def test_health_response_is_documented_in_openapi() -> None:
    schema = client.get("/openapi.json").json()

    operation = schema["paths"]["/api/v1/health"]["get"]
    assert operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"] == "#/components/schemas/HealthResponse"


def test_cors_allows_only_local_frontend_origin() -> None:
    allowed = client.options(
        "/api/v1/health",
        headers={"Origin": "http://127.0.0.1:5173", "Access-Control-Request-Method": "GET"},
    )
    denied = client.options(
        "/api/v1/health",
        headers={"Origin": "https://example.invalid", "Access-Control-Request-Method": "GET"},
    )

    assert allowed.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert "access-control-allow-origin" not in denied.headers
