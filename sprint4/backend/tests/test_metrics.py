from fastapi.testclient import TestClient

from app.main import app
from app.api import metrics as metrics_api
from app.services import metrics_service


client = TestClient(app)


def test_metrics_endpoint_returns_frozen_test_split_with_provenance():
    response = client.get("/api/v1/forecasts/metrics")

    assert response.status_code == 200
    body = response.json()
    assert body["model_identifier"] == "two_horizon_frozen"
    assert body["model_segment"] == "all"
    assert body["evaluation_split"] == "synthetic 2025 test split"
    assert body["evaluation_start_date"] == "2025-01-01"
    assert body["evaluation_end_date"] == "2025-12-31"
    assert body["data_classification"] == "synthetic"
    assert body["source_artifact"].endswith("capesize_h1_h60/models/test_metrics.csv")
    assert [item["horizon_days"] for item in body["metrics"]] == [30, 60]
    assert body["metrics"][0]["rows"] == 4020
    assert body["metrics"][1]["rows"] == 3660


def test_metrics_endpoint_distinguishes_capesize_and_non_capesize_segments():
    capesize = client.get("/api/v1/forecasts/metrics", params={"segment": "capesize"}).json()
    other = client.get("/api/v1/forecasts/metrics", params={"segment": "non_capesize"}).json()

    assert capesize["model_segment"] == "capesize"
    assert capesize["metrics"][0]["rows"] == 1340
    assert other["model_segment"] == "non_capesize"
    assert other["metrics"][0]["rows"] == 2680


def test_all_metrics_match_frozen_test_metrics_artifact():
    import csv
    from pathlib import Path

    artifact = Path(__file__).resolve().parents[3] / "FreightForcasting/data/processed/capesize_h1_h60/models/test_metrics.csv"
    with artifact.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    segment_rows = {"all": "all", "capesize": "capesize", "non_capesize": "original"}
    fields = {
        "rows": "Rows", "q10_pinball": "Q10 Pinball Loss", "q50_pinball": "Q50 Pinball Loss",
        "q90_pinball": "Q90 Pinball Loss", "q50_mae": "Q50 MAE", "q50_rmse": "Q50 RMSE",
        "q50_mape": "Q50 MAPE (%)", "interval_coverage": "Q10-Q90 Coverage (%)",
        "interval_width": "Average Interval Width",
    }
    for segment, source_segment in segment_rows.items():
        response = client.get("/api/v1/forecasts/metrics", params={"segment": segment})
        assert response.status_code == 200
        expected = [row for row in rows if row["Model"] == "two_horizon_frozen" and row["Segment"] == source_segment]
        actual = response.json()["metrics"]
        assert [item["horizon_days"] for item in actual] == [int(row["Horizon"]) for row in expected]
        for item, row in zip(actual, expected, strict=True):
            for api_field, csv_field in fields.items():
                assert item[api_field] == float(row[csv_field])


def test_metrics_endpoint_rejects_unknown_segment():
    response = client.get("/api/v1/forecasts/metrics", params={"segment": "experimental"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"


def test_metrics_unavailable_is_sanitized(monkeypatch):
    def unavailable(_, __):
        raise metrics_service.MetricsUnavailable("private local path must not escape")

    monkeypatch.setattr(metrics_api, "get_metrics_service", lambda: type("UnavailableService", (), {"get": unavailable})())
    response = client.get("/api/v1/forecasts/metrics")

    assert response.status_code == 503
    assert response.json() == {"error": {"code": "evaluation_metrics_unavailable", "message": "Frozen historical evaluation metrics are unavailable."}}
    assert "private local path" not in response.text
