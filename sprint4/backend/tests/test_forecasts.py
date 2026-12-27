from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api import forecasts as forecast_api
from app.main import app
from app.services.forecast_service import ForecastServiceUnavailable, get_forecast_service


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(scope="module")
def service():
    return get_forecast_service()


def request_body(scenario: dict[str, str], horizon: int) -> dict[str, object]:
    return {**scenario, "as_of_date": "2025-12-31", "horizon_days": horizon}


def test_capabilities_match_loaded_frozen_adapter(client: TestClient, service) -> None:
    response = client.get("/api/v1/forecasts/capabilities")

    assert response.status_code == 200
    body = response.json()
    assert body["forecast_service_available"] is True
    assert body["supported_horizons"] == [30, 60]
    assert {
        (item["route_id"], item["vessel_class"], item["commodity"])
        for item in body["supported_scenarios"]
    } == set(service._adapter.support_matrix)
    assert len(body["supported_scenarios"]) == 12
    assert body["earliest_observation_date"] == "2021-01-01"
    assert body["latest_observation_date"] == "2025-12-31"
    assert body["model_sha256"] == service._adapter.model_sha256
    assert body["calibration_sha256"] == service._adapter.calibration_sha256
    assert body["data_source_classification"] == "synthetic"


@pytest.mark.parametrize("horizon", [30, 60])
def test_forecast_matches_original_adapter_and_preserves_provenance(
    client: TestClient, service, horizon: int
) -> None:
    scenario = {"route_id": "AUS-HYD-HLD", "vessel_class": "Handymax", "commodity": "thermal_coal"}
    request = request_body(scenario, horizon)
    original = service._adapter.predict_distribution(
        route_id=scenario["route_id"],
        vessel_class=scenario["vessel_class"],
        commodity=scenario["commodity"],
        as_of_date=date.fromisoformat(str(request["as_of_date"])),
        horizon_days=horizon,
    )

    response = client.post("/api/v1/forecasts", json=request)

    assert response.status_code == 200
    body = response.json()
    assert body["request_id"]
    assert body["target_date"] == f"2026-{'01-30' if horizon == 30 else '03-01'}"
    assert body["horizon_days"] == horizon
    for api_field, adapter_value in (
        ("q10_raw", original.q10_raw),
        ("q50_raw", original.q50_raw),
        ("q90_raw", original.q90_raw),
        ("q10_calibrated", original.q10_calibrated),
        ("q50", original.q50),
        ("q90_calibrated", original.q90_calibrated),
    ):
        assert abs(Decimal(str(body[api_field])) - adapter_value) < Decimal("1e-12")
    assert body["q10_calibrated"] <= body["q50"] <= body["q90_calibrated"]
    assert Decimal(str(body["prediction_interval_width"])) == (
        original.q90_calibrated - original.q10_calibrated
    )
    assert body["latest_observation_date"] <= body["as_of_date"]
    assert body["model_sha256"] == original.model_sha256
    assert body["calibration_sha256"] == original.calibration_sha256
    assert body["feature_contract_sha256"] == original.feature_contract_sha256
    assert body["currency"] == "USD"
    assert body["rate_unit"] == "USD/DMT"
    assert body["data_classification"] == "synthetic"
    assert body["validation_status"] == "valid"
    assert "/" not in body["calibration_provenance"]


def test_all_supported_scenarios_work_for_both_horizons(client: TestClient, service) -> None:
    capabilities = client.get("/api/v1/forecasts/capabilities")
    assert capabilities.status_code == 200
    supported = capabilities.json()["supported_scenarios"]
    assert len(supported) == 12
    assert {
        (item["route_id"], item["vessel_class"], item["commodity"])
        for item in supported
    } == set(service._adapter.support_matrix)
    for scenario in sorted(supported, key=lambda item: (item["route_id"], item["vessel_class"], item["commodity"])):
        for horizon in (30, 60):
            response = client.post("/api/v1/forecasts", json=request_body(scenario, horizon))
            assert response.status_code == 200, (scenario, horizon, response.text)
            body = response.json()
            assert body["route_id"] == scenario["route_id"]
            assert body["vessel_class"] == scenario["vessel_class"]
            assert body["commodity"] == scenario["commodity"]
            assert body["currency"] == "USD"
            assert body["rate_unit"] == "USD/DMT"
            assert body["data_classification"] == "synthetic"
            assert body["model_identifier"] == capabilities.json()["model_identifier"]
            assert body["calibration_sha256"] == capabilities.json()["calibration_sha256"]
            assert all(
                Decimal(str(body[field])).is_finite() and Decimal(str(body[field])) > 0
                for field in ("q10_calibrated", "q50", "q90_calibrated")
            )
            assert body["q10_calibrated"] <= body["q50"] <= body["q90_calibrated"]
            assert body["target_date"] == (date(2025, 12, 31) + timedelta(days=horizon)).isoformat()
            assert body["latest_observation_date"] <= body["as_of_date"]


@pytest.mark.parametrize("origin", ["2024-12-31", "2025-06-30", "2025-12-31"])
def test_point_in_time_forecasts_match_adapter_and_repeat_deterministically(
    client: TestClient, service, origin: str
) -> None:
    scenario = {"route_id": "AUS-HYD-HLD", "vessel_class": "Handymax", "commodity": "thermal_coal"}
    for horizon in (30, 60):
        request = {**scenario, "as_of_date": origin, "horizon_days": horizon}
        adapter_result = service._adapter.predict_distribution(
            route_id=scenario["route_id"], vessel_class=scenario["vessel_class"],
            commodity=scenario["commodity"], as_of_date=date.fromisoformat(origin), horizon_days=horizon,
        )
        first = client.post("/api/v1/forecasts", json=request)
        second = client.post("/api/v1/forecasts", json=request)
        assert first.status_code == second.status_code == 200
        first_body, second_body = first.json(), second.json()
        assert first_body["target_date"] == (date.fromisoformat(origin) + timedelta(days=horizon)).isoformat()
        assert first_body["latest_observation_date"] <= origin
        assert first_body["q10_calibrated"] == second_body["q10_calibrated"]
        assert first_body["q50"] == second_body["q50"]
        assert first_body["q90_calibrated"] == second_body["q90_calibrated"]
        assert abs(Decimal(str(first_body["q10_calibrated"])) - adapter_result.q10_calibrated) < Decimal("1e-12")
        assert abs(Decimal(str(first_body["q50"])) - adapter_result.q50) < Decimal("1e-12")
        assert abs(Decimal(str(first_body["q90_calibrated"])) - adapter_result.q90_calibrated) < Decimal("1e-12")


@pytest.mark.parametrize(
    ("payload", "code", "status"),
    [
        ({"route_id": "UNSUPPORTED", "vessel_class": "Handymax", "commodity": "thermal_coal", "as_of_date": "2025-12-31", "horizon_days": 30}, "unsupported_forecast", 422),
        ({"route_id": "AUS-HYD-HLD", "vessel_class": "Capesize", "commodity": "thermal_coal", "as_of_date": "2025-12-31", "horizon_days": 30}, "unsupported_forecast", 422),
        ({"route_id": "AUS-HYD-HLD", "vessel_class": "Handymax", "commodity": "thermal_coal", "as_of_date": "2025-12-31", "horizon_days": 45}, "unsupported_forecast", 422),
        ({"route_id": "AUS-HYD-HLD", "vessel_class": "Handymax", "commodity": "thermal_coal", "as_of_date": "not-a-date", "horizon_days": 30}, "invalid_input", 422),
        ({"route_id": "AUS-HYD-HLD", "vessel_class": "Handymax", "commodity": "thermal_coal", "as_of_date": "2021-01-01", "horizon_days": 30}, "insufficient_history", 422),
        ({"route_id": "AUS-HYD-HLD", "vessel_class": "Handymax", "commodity": "thermal_coal", "as_of_date": "2026-01-01", "horizon_days": 30}, "stale_data", 409),
    ],
)
def test_forecast_errors_are_structured_and_sanitized(
    client: TestClient, payload: dict[str, object], code: str, status: int
) -> None:
    response = client.post("/api/v1/forecasts", json=payload)

    assert response.status_code == status
    body = response.json()
    assert body["error"]["code"] == code
    assert "Traceback" not in response.text
    assert "/Users/" not in response.text


def test_model_unavailable_returns_sanitized_503(client: TestClient, monkeypatch) -> None:
    def unavailable():
        raise ForecastServiceUnavailable("private diagnostic path must not escape")

    monkeypatch.setattr(forecast_api, "get_forecast_service", unavailable)

    response = client.get("/api/v1/forecasts/capabilities")

    assert response.status_code == 503
    assert response.json() == {
        "error": {"code": "model_unavailable", "message": "The frozen research forecast service is unavailable."}
    }
    assert "private diagnostic" not in response.text
    prediction = client.post("/api/v1/forecasts", json=request_body({
        "route_id": "AUS-HYD-HLD", "vessel_class": "Handymax", "commodity": "thermal_coal",
    }, 30))
    assert prediction.status_code == 503
    assert prediction.json()["error"]["code"] == "model_unavailable"
    assert "private diagnostic" not in prediction.text
