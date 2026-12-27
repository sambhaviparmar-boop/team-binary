"""Live database checks run only when explicitly pointed at the isolated test schema."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.services.forecast_history import ForecastHistoryRepository, IdempotencyConflict
from app.services.forecast_service import get_forecast_service


settings = get_settings()
pytestmark = pytest.mark.skipif(
    not settings.forecast_history_database_url or settings.forecast_history_schema != "sprint4_test",
    reason="Set an isolated Sprint 4 history test database and sprint4_test schema.",
)
client = TestClient(app)
REQUEST = {
    "route_id": "AUS-HYD-HLD",
    "vessel_class": "Handymax",
    "commodity": "thermal_coal",
    "as_of_date": "2025-12-31",
    "horizon_days": 30,
}


def generate(key):
    return client.post("/api/v1/forecasts", json=REQUEST, headers={"Idempotency-Key": str(key)})


def test_live_insert_detail_filter_and_pagination():
    key = uuid4()
    response = generate(key)
    assert response.status_code == 200
    saved = response.json()
    assert saved["persistence_status"] == "saved"
    assert saved["idempotency_key"] == str(key)
    assert saved["target_date"] == "2026-01-30"
    detail = client.get(f"/api/v1/forecasts/runs/{saved['request_id']}")
    assert detail.status_code == 200
    assert detail.json() == saved
    page = client.get("/api/v1/forecasts/runs", params={
        "route_id": REQUEST["route_id"], "vessel_class": REQUEST["vessel_class"],
        "commodity": REQUEST["commodity"], "horizon_days": 30, "origin_date": REQUEST["as_of_date"],
        "limit": 1, "offset": 0,
    })
    assert page.status_code == 200
    assert page.json()["total"] >= 1
    assert page.json()["limit"] == 1
    assert len(page.json()["items"]) == 1
    assert page.json()["items"][0]["request_id"] == saved["request_id"]
    assert client.get("/api/v1/forecasts/runs/not-a-uuid").status_code == 422
    assert client.get(f"/api/v1/forecasts/runs/{uuid4()}").status_code == 404


def test_idempotent_retry_returns_original_and_conflicting_payload_is_rejected():
    key = uuid4()
    original = generate(key)
    retry = generate(key)
    assert original.status_code == retry.status_code == 200
    assert retry.json()["request_id"] == original.json()["request_id"]
    assert client.post("/api/v1/forecasts", json={**REQUEST, "horizon_days": 60}, headers={"Idempotency-Key": str(key)}).status_code == 409


def test_concurrent_same_key_creates_one_record():
    repository = ForecastHistoryRepository(settings.forecast_history_database_url, "sprint4_test")
    key = uuid4()
    request = get_forecast_service().predict(__import__("app.schemas.forecast", fromlist=["ForecastRequest"]).ForecastRequest(**REQUEST))
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: repository.save(request.model_copy(update={"request_id": str(uuid4())}), key), range(4)))
    assert len({result.request_id for result in results}) == 1
    assert all(result.persistence_status == "saved" for result in results)


def test_database_unavailable_keeps_valid_forecast_unsaved(monkeypatch):
    from app.api import forecasts
    from app.services.forecast_history import ForecastHistoryUnavailable

    class UnavailableRepository:
        def save(self, *_):
            raise ForecastHistoryUnavailable("database details remain sanitized")

    monkeypatch.setattr(forecasts, "get_forecast_history_repository", lambda: UnavailableRepository())
    response = client.post("/api/v1/forecasts", json=REQUEST, headers={"Idempotency-Key": str(uuid4())})
    assert response.status_code == 200
    assert response.json()["validation_status"] == "valid"
    assert response.json()["persistence_status"] == "unsaved"
    assert "Retry" in response.json()["persistence_error"]


def test_repository_rejects_conflicting_key_directly():
    repository = ForecastHistoryRepository(settings.forecast_history_database_url, "sprint4_test")
    key = uuid4()
    original = get_forecast_service().predict(__import__("app.schemas.forecast", fromlist=["ForecastRequest"]).ForecastRequest(**REQUEST))
    repository.save(original, key)
    conflicting = get_forecast_service().predict(__import__("app.schemas.forecast", fromlist=["ForecastRequest"]).ForecastRequest(**{**REQUEST, "horizon_days": 60}))
    with pytest.raises(IdempotencyConflict):
        repository.save(conflicting, key)
