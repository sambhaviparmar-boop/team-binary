"""Targeted tests for Dashboard 1 Phase 5.2 on-demand LightGBM forecasting."""

from datetime import date, datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from backend.app.api.routes.forecast import get_forecast_service
from backend.app.database import freight_repository as repo_mod
from backend.app.database.freight_repository import FreightDataError, FreightSnapshot
from backend.app.main import create_app
from backend.app.schemas.forecast import ForecastQuery
from backend.app.services import forecast as forecast_svc_mod
from backend.app.services.forecast import ForecastService, get_inference_engine, load_evaluation_metric
from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH, ForecastInference
from FreightForcasting.simulated_live.inference import CALIBRATION_SHA, MODEL_SHA


def test_valid_30_and_60_day_forecasts_via_csv():
    app = create_app()
    client = TestClient(app)

    r30 = client.get("/api/v1/dashboard/overview/forecasts?source=research_csv&horizon_days=30")
    assert r30.status_code == 200
    assert r30.headers.get("cache-control") == "no-store"
    b30 = r30.json()
    assert b30["status"] == "ready"
    assert b30["forecast_origin"] == "2026-01-01"
    assert b30["observation_cutoff"] == "2025-12-31"
    assert b30["target_date"] == "2026-01-31"
    assert b30["provenance"]["source"] == "research_csv"
    assert b30["provenance"]["mode"] == "on_demand_historical_inference"
    assert b30["provenance"]["classification"] == "HISTORICAL_SYNTHETIC_BENCHMARK"
    assert b30["provenance"]["operational_ready"] is False
    assert b30["provenance"]["model_checksum"] == MODEL_SHA
    assert b30["provenance"]["calibration_checksum"] == CALIBRATION_SHA
    assert len(b30["forecasts"]) == 12
    for row in b30["forecasts"]:
        assert 0 < row["q10"] <= row["q50"] <= row["q90"]
        assert row["rate_unit"] == "USD/DMT"
        assert row["horizon_days"] == 30
    assert b30["evaluation"]["status"] == "verified"
    assert b30["evaluation"]["segment"] == "all"

    r60 = client.get("/api/v1/dashboard/overview/forecasts?source=research_csv&horizon_days=60&route_id=AUS-HYD-PRD&vessel_class=Capesize&commodity=thermal_coal")
    assert r60.status_code == 200
    b60 = r60.json()
    assert b60["target_date"] == "2026-03-02"
    assert len(b60["forecasts"]) == 1
    assert b60["forecasts"][0]["horizon_days"] == 60
    assert b60["evaluation"]["segment"] == "vessel_class"
    assert b60["evaluation"]["segment_value"] == "Capesize"


def test_unsupported_horizon_and_scenario_rejected():
    client = TestClient(create_app())
    bad_h = client.get("/api/v1/dashboard/overview/forecasts?source=research_csv&horizon_days=15")
    assert bad_h.status_code == 422

    bad_s = client.get("/api/v1/dashboard/overview/forecasts?source=research_csv&route_id=AUS-HYD-HLD&vessel_class=Capesize")
    assert bad_s.status_code == 422
    assert bad_s.json()["detail"]["code"] == "UNSUPPORTED_SCENARIO"


def test_invalid_origin_and_insufficient_lookback_rejected():
    client = TestClient(create_app())
    too_early = client.get("/api/v1/dashboard/overview/forecasts?source=research_csv&origin=2021-01-30")
    assert too_early.status_code == 422
    assert too_early.json()["detail"]["code"] == "INSUFFICIENT_LOOKBACK"

    too_late = client.get("/api/v1/dashboard/overview/forecasts?source=research_csv&origin=2026-01-02")
    assert too_late.status_code == 422
    assert too_late.json()["detail"]["code"] == "INVALID_FORECAST_ORIGIN"


def test_point_in_time_leakage_prevention_and_exact_feature_contract():
    captured = {}

    class SpyEngine:
        def forecast(self, obs, *, origin, cutoff, data_source_classification, data_provider_version):
            captured["max_date"] = obs["assessment_date"].max().date().isoformat()
            captured["min_date"] = obs["assessment_date"].min().date().isoformat()
            captured["origin"] = origin
            captured["cutoff"] = cutoff
            return pd.DataFrame([{
                "forecast_id": "id1", "route_id": "AUS-HYD-PRD", "origin_port": "Hay Point",
                "destination_port": "Paradip", "vessel_class": "Capesize", "commodity": "thermal_coal",
                "horizon_days": 30, "forecast_origin": origin, "observation_cutoff": cutoff,
                "target_date": "2025-10-01", "q10": 15.0, "q50": 18.0, "q90": 22.0,
                "raw_quantile_crossing": False, "model_version": "v1",
                "model_checksum": MODEL_SHA, "calibration_checksum": CALIBRATION_SHA,
                "input_snapshot_checksum": "c" * 64,
            }])

    svc = ForecastService(engine_factory=lambda: SpyEngine())
    res = svc.forecasts(ForecastQuery(source="research_csv", origin=date(2025, 9, 1), horizon_days=30))
    assert res.status == "ready"
    assert captured["cutoff"] == "2025-08-31"
    assert captured["max_date"] == "2025-08-31"
    assert captured["min_date"] == "2025-08-02"

    # Missing BDI/BPI proxy columns fail closed with 502
    class NoProxyRepo:
        def load(self, source):
            df = pd.DataFrame([{
                "assessment_date": pd.Timestamp("2025-01-01"), "record_id": "1",
                "route_id": "AUS-HYD-PRD", "origin_port": "Hay Point", "destination_port": "Paradip",
                "vessel_class": "Capesize", "commodity": "thermal_coal",
                "freight_rate_usd_per_tonne": 20.0, "rate_unit": "USD/DMT", "target_data_type": "synthetic",
            }])
            return FreightSnapshot(df, source, datetime.now(timezone.utc), "a" * 64)

    with pytest.raises(FreightDataError) as err:
        ForecastService(repository=NoProxyRepo(), engine_factory=lambda: SpyEngine()).forecasts(ForecastQuery())
    assert err.value.status_code == 502
    assert err.value.code == "FORECAST_INPUTS_UNAVAILABLE"


def test_quantile_ordering_violation_rejected():
    class BadOutputEngine:
        def forecast(self, obs, **kwargs):
            return pd.DataFrame([{
                "forecast_id": "id1", "route_id": "AUS-HYD-PRD", "origin_port": "Hay Point",
                "destination_port": "Paradip", "vessel_class": "Capesize", "commodity": "thermal_coal",
                "horizon_days": 30, "forecast_origin": "2026-01-01", "observation_cutoff": "2025-12-31",
                "target_date": "2026-01-31", "q10": 25.0, "q50": 18.0, "q90": 22.0,
                "raw_quantile_crossing": False, "model_version": "v1",
                "model_checksum": MODEL_SHA, "calibration_checksum": CALIBRATION_SHA,
                "input_snapshot_checksum": "c" * 64,
            }])

    svc = ForecastService(engine_factory=lambda: BadOutputEngine())
    with pytest.raises(FreightDataError) as err:
        svc.forecasts(ForecastQuery(source="research_csv"))
    assert err.value.status_code == 502
    assert err.value.code == "FORECAST_OUTPUT_INVALID"


def test_missing_or_corrupted_model_and_checksum_mismatch(monkeypatch, tmp_path):
    # Checksum mismatch before deserialization (joblib.load must NOT be called)
    called = []
    monkeypatch.setattr("FreightForcasting.forecast_inference.joblib.load", lambda *a, **k: called.append(1))
    with pytest.raises(ValueError, match="checksum mismatch"):
        ForecastInference(CAPESIZE_MODEL_PATH, artifact_checksums=("0" * 64, CALIBRATION_SHA))
    assert called == []

    # Missing model artifact via get_inference_engine -> sanitized 503
    monkeypatch.setattr(forecast_svc_mod, "_cached_engine", None)
    monkeypatch.setattr("FreightForcasting.simulated_live.inference.DateIndependentInference", lambda: (_ for _ in ()).throw(FileNotFoundError("secret/path/model.joblib")))
    with pytest.raises(FreightDataError) as err:
        get_inference_engine()
    assert err.value.status_code == 503
    assert err.value.code == "MODEL_INTEGRITY_FAILED"
    assert "secret/path" not in err.value.message


def test_missing_ml_runtime_returns_sanitized_503(monkeypatch):
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("FreightForcasting.simulated_live.inference"):
            raise ModuleNotFoundError("No module named 'lightgbm'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(forecast_svc_mod, "_cached_engine", None)
    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(FreightDataError) as err:
        get_inference_engine()
    assert err.value.status_code == 503
    assert err.value.code == "FORECAST_RUNTIME_UNAVAILABLE"


def test_source_isolation_no_silent_fallback_and_sanitized_errors(monkeypatch):
    app = create_app()
    client = TestClient(app)

    # Research source enum rejected on historical forecast endpoint
    bad_src = client.get("/api/v1/dashboard/overview/forecasts?source=rolling_research")
    assert bad_src.status_code == 422

    # PostgreSQL failure never silently falls back to CSV and hides DSN/secrets
    monkeypatch.setattr(repo_mod, "_database_url", lambda: "postgresql://user:supersecret@localhost/freightiq")
    monkeypatch.setattr(repo_mod, "load_freight_observations", lambda **k: (_ for _ in ()).throw(RuntimeError("postgresql://user:supersecret@localhost/freightiq")))
    res = client.get("/api/v1/dashboard/overview/forecasts?source=postgresql")
    assert res.status_code == 503
    assert res.json()["detail"]["code"] == "DATABASE_UNAVAILABLE"
    assert "supersecret" not in res.text


def test_evaluation_metric_scope_and_unavailable(monkeypatch, tmp_path):
    m_all = load_evaluation_metric(30, None)
    assert m_all.status == "verified"
    assert m_all.segment == "all"
    assert "pooled across all 12 scenarios" in m_all.scope_note

    m_cape = load_evaluation_metric(60, "Capesize")
    assert m_cape.status == "verified"
    assert m_cape.segment == "vessel_class"
    assert m_cape.segment_value == "Capesize"

    monkeypatch.setattr(forecast_svc_mod, "EVALUATION_METRICS_PATH", tmp_path / "missing.csv")
    m_missing = load_evaluation_metric(30, None)
    assert m_missing.status == "unavailable"


def test_model_reuse_and_bounded_concurrency(monkeypatch):
    monkeypatch.setattr(forecast_svc_mod, "_cached_engine", None)
    e1 = get_inference_engine()
    e2 = get_inference_engine()
    assert e1 is e2

    class BusyGate:
        def acquire(self, timeout=None):
            return False
        def release(self):
            pass

    monkeypatch.setattr(forecast_svc_mod, "_inference_gate", BusyGate())
    with pytest.raises(FreightDataError) as err:
        ForecastService().forecasts(ForecastQuery(source="research_csv"))
    assert err.value.status_code == 503
    assert err.value.code == "FORECAST_BUSY"


def test_historical_vs_research_classification_separation():
    client = TestClient(create_app())
    hist = client.get("/api/v1/dashboard/overview/forecasts?source=research_csv").json()
    assert hist["provenance"]["classification"] == "HISTORICAL_SYNTHETIC_BENCHMARK"
    assert hist["provenance"]["mode"] == "on_demand_historical_inference"
    assert hist["provenance"]["operational_ready"] is False
