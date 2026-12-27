import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.services import history_service


client = TestClient(app)
BASE = {
    "route_id": "AUS-HYD-HLD",
    "vessel_class": "Handymax",
    "commodity": "thermal_coal",
    "start_date": "2025-12-29",
    "end_date": "2025-12-31",
}


def test_history_returns_sorted_filtered_points_and_source_metadata():
    response = client.get("/api/v1/forecasts/history", params=BASE)
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "research_csv"
    assert body["route_id"] == BASE["route_id"]
    assert body["observation_count"] == 3
    assert [point["assessment_date"] for point in body["observations"]] == [
        "2025-12-29", "2025-12-30", "2025-12-31"
    ]
    assert all(point["rate_unit"] == "USD/DMT" for point in body["observations"])
    assert all(point["data_classification"] == "synthetic" for point in body["observations"])
    assert body["source_identity"] == ["S1;S2;S3;S4;S5"]
    assert {point["source_identity"] for point in body["observations"]} == {"S1;S2;S3;S4;S5"}
    assert body["data_classification"] == "synthetic"
    assert body["index_classification"] == "synthetic_proxy_not_historical_observation"
    assert body["latest_available_observation_date"] == "2025-12-31"


def test_all_twelve_verified_scenarios_have_historical_points():
    from FreightForcasting.freight_data import load_research_observations

    frame = load_research_observations()
    actual_scenarios = set(frame[["route_id", "vessel_class", "commodity"]].drop_duplicates().itertuples(index=False, name=None))
    assert actual_scenarios == history_service.SUPPORTED_SCENARIOS
    for route_id, vessel_class, commodity in sorted(history_service.SUPPORTED_SCENARIOS):
        matching = frame.loc[
            frame["route_id"].eq(route_id)
            & frame["vessel_class"].eq(vessel_class)
            & frame["commodity"].eq(commodity)
        ]
        expected_provenance = set(matching["source_reference"].astype(str))
        response = client.get("/api/v1/forecasts/history", params={
            **BASE,
            "route_id": route_id,
            "vessel_class": vessel_class,
            "commodity": commodity,
        })
        assert response.status_code == 200
        assert response.json()["observation_count"] == 3


def test_complete_historical_coverage_for_all_scenarios_matches_research_loader():
    from datetime import date
    from math import isfinite
    from FreightForcasting.freight_data import load_research_observations

    frame = load_research_observations()
    assert len(frame) == 21912
    assert frame["assessment_date"].min() == "2021-01-01"
    assert frame["assessment_date"].max() == "2025-12-31"
    assert not frame.duplicated(["route_id", "vessel_class", "commodity", "assessment_date"]).any()
    for route_id, vessel_class, commodity in sorted(history_service.SUPPORTED_SCENARIOS):
        matching = frame.loc[
            frame["route_id"].eq(route_id)
            & frame["vessel_class"].eq(vessel_class)
            & frame["commodity"].eq(commodity)
        ]
        expected_provenance = set(matching["source_reference"].astype(str))
        response = client.get("/api/v1/forecasts/history", params={
            "route_id": route_id, "vessel_class": vessel_class, "commodity": commodity,
            "start_date": "2021-01-01", "end_date": "2025-12-31", "source": "research_csv",
        })
        assert response.status_code == 200, response.text
        body = response.json()
        points = body["observations"]
        assert body["observation_count"] == len(points) == 1826
        dates = [point["assessment_date"] for point in points]
        assert dates == sorted(dates)
        assert len(dates) == len(set(dates))
        assert dates[0] == "2021-01-01" and dates[-1] == "2025-12-31"
        assert all(isfinite(point["freight_rate"]) and point["freight_rate"] > 0 for point in points)
        assert {point["rate_unit"] for point in points} == {"USD/DMT"}
        assert {point["data_classification"] for point in points} == {"synthetic"}
        assert body["source"] == "research_csv" and body["data_classification"] == "synthetic"
        assert set(body["source_identity"]) == expected_provenance
        assert {point["source_identity"] for point in points} == expected_provenance
        assert date.fromisoformat(dates[-1]) <= date.fromisoformat("2025-12-31")


def test_history_rejects_unsupported_scenario_and_bad_range():
    unsupported = client.get("/api/v1/forecasts/history", params={**BASE, "vessel_class": "Post-Panamax"})
    assert unsupported.status_code == 422
    assert unsupported.json()["error"]["code"] == "unsupported_scenario"
    reversed_range = client.get("/api/v1/forecasts/history", params={**BASE, "start_date": "2025-12-31", "end_date": "2025-12-29"})
    assert reversed_range.status_code == 422
    assert reversed_range.json()["error"]["code"] == "invalid_date_range"


def test_history_rejects_ranges_outside_available_data():
    response = client.get("/api/v1/forecasts/history", params={**BASE, "end_date": "2026-01-01"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "date_out_of_range"


def test_explicit_database_failure_does_not_fall_back_to_csv(monkeypatch):
    def unavailable():
        raise RuntimeError("database unavailable")

    def csv_must_not_run():
        raise AssertionError("CSV fallback was attempted")

    monkeypatch.setattr(history_service, "_load_database", unavailable)
    monkeypatch.setattr(history_service, "_load_csv", csv_must_not_run)
    history_service._cached_csv.cache_clear()
    response = client.get("/api/v1/forecasts/history", params={**BASE, "source": "database"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "historical_source_unavailable"
    assert "no fallback" in response.json()["error"]["message"]
    history_service._cached_csv.cache_clear()


def test_database_loader_is_called_only_for_explicit_database_source(monkeypatch):
    from FreightForcasting.freight_data import load_research_observations

    csv_frame = load_research_observations()
    called = []

    def database_loader():
        called.append("database")
        return csv_frame

    monkeypatch.setattr(history_service, "_load_database", database_loader)
    service = history_service.HistoricalDataService()
    request = history_service.HistoricalObservationQuery(
        **{**BASE, "source": "database"}
    )
    result = service.query(request)
    assert called == ["database"]
    assert result.source == "database"


def test_existing_loaders_reject_duplicates_and_missing_dataset_rows(monkeypatch):
    real = history_service._cached_csv()
    matching = real.loc[
        real["route_id"].eq(BASE["route_id"])
        & real["vessel_class"].eq(BASE["vessel_class"])
        & real["commodity"].eq(BASE["commodity"])
        & real["assessment_date"].eq(BASE["end_date"])
    ]
    duplicate = pd.concat([matching, matching], ignore_index=True)
    monkeypatch.setattr(history_service, "_cached_csv", lambda: duplicate)
    duplicate_response = client.get("/api/v1/forecasts/history", params={
        **BASE, "start_date": BASE["end_date"], "end_date": BASE["end_date"]
    })
    assert duplicate_response.status_code == 503
    assert duplicate_response.json()["error"]["code"] == "invalid_source_data"

    one_real_observation = real.loc[
        real["route_id"].eq(BASE["route_id"])
        & real["vessel_class"].eq(BASE["vessel_class"])
        & real["commodity"].eq(BASE["commodity"])
        & real["assessment_date"].eq(BASE["end_date"])
    ]
    monkeypatch.setattr(history_service, "_cached_csv", lambda: one_real_observation)
    range_response = client.get("/api/v1/forecasts/history", params={
        **BASE, "start_date": BASE["end_date"], "end_date": BASE["end_date"]
    })
    assert range_response.status_code == 200
    assert range_response.json()["observation_count"] == 1
    assert [point["assessment_date"] for point in range_response.json()["observations"]] == [BASE["end_date"]]
