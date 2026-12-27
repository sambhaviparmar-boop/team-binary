from datetime import datetime, timezone
from decimal import Decimal

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.api.routes.overview import get_overview_service
from backend.app.database import freight_repository as repository_module
from backend.app.database.freight_repository import FreightDataError, FreightRepository, FreightSnapshot
from backend.app.main import create_app
from backend.app.schemas.overview import OverviewQuery
from backend.app.services.overview import OverviewService


@pytest.fixture
def records():
    return pd.DataFrame([
        {"assessment_date": pd.Timestamp(day), "record_id": str(index), "route_id": route,
         "origin_port": "Hay Point", "destination_port": port, "vessel_class": vessel,
         "commodity": "thermal_coal", "freight_rate_usd_per_tonne": rate,
         "rate_unit": "USD/DMT", "target_data_type": "synthetic"}
        for index, (day, route, port, vessel, rate) in enumerate([
            ("2025-01-01", "HLD", "Haldia", "Handymax", 10.0),
            ("2025-01-02", "HLD", "Haldia", "Handymax", 20.0),
            ("2025-01-02", "PRD", "Paradip", "Panamax", 30.0),
            ("2025-02-01", "PRD", "Paradip", "Panamax", 40.0),
        ])
    ])


@pytest.fixture
def service(records):
    class Repository:
        def load(self, source):
            return FreightSnapshot(records.copy(), source, datetime.now(timezone.utc), "a" * 64)
    return OverviewService(Repository())


def test_kpis_derive_from_observations_without_forcing_documented_counts(service):
    result = service.overview(OverviewQuery())
    assert result.kpis.average_freight_rate == 25
    assert result.kpis.historical_observation_count == 4
    assert result.kpis.distinct_route_count == 2
    assert result.kpis.supported_series_count == 2
    assert result.kpis.vessel_classes == ["Handymax", "Panamax"]
    assert result.kpis.commodities == ["thermal_coal"]
    assert result.kpis.latest_observation_date.isoformat() == "2025-02-01"
    assert result.provenance.benchmark_matches_documented is False
    assert result.provenance.stale is True


def test_exact_combo_and_inclusive_dates(service):
    result = service.overview(OverviewQuery(route_id="PRD", vessel_class="Panamax", commodity="thermal_coal", start_date="2025-01-02", end_date="2025-01-02"))
    assert result.kpis.historical_observation_count == 1
    assert result.kpis.average_freight_rate == 30


@pytest.mark.parametrize("query", [
    {"route_id": "HLD", "vessel_class": "Panamax"},
    {"route_id": "UNKNOWN"}, {"commodity": "coking_coal"},
])
def test_categorical_values_are_validated_as_complete_scenario_intersections(service, query):
    with pytest.raises(FreightDataError, match="combination") as error:
        service.overview(OverviewQuery(**query))
    assert error.value.code == "UNSUPPORTED_SCENARIO"
    assert error.value.status_code == 422


def test_empty_range_keeps_null_rate_and_zero_counts(service):
    query = OverviewQuery(start_date="2030-01-01", end_date="2030-01-31")
    result = service.overview(query)
    assert result.status == "empty"
    assert result.kpis.average_freight_rate is None
    assert result.kpis.historical_observation_count == 0
    assert result.kpis.latest_observation_date is None
    assert service.trends(query).points == []
    assert len(service.filters(query).scenarios) == 2


def test_monthly_aggregation_uses_observations_not_mean_of_series_means(service):
    result = service.trends(OverviewQuery())
    assert [(point.date.isoformat(), point.average_freight_rate, point.observation_count) for point in result.points] == [
        ("2025-01-01", 20.0, 3), ("2025-02-01", 40.0, 1),
    ]
    assert len(service.trends(OverviewQuery(granularity="day")).points) == 3


def test_invalid_dates_rejected_before_loading():
    with pytest.raises(ValidationError):
        OverviewQuery(start_date="2025-02-30")
    with pytest.raises(ValidationError):
        OverviewQuery(start_date="2025-02-01", end_date="2025-01-01")


def test_repository_calls_existing_full_capesize_loader_with_session_read_only(monkeypatch, records):
    monkeypatch.setattr(repository_module, "_database_url", lambda: "postgresql://example:fake@localhost/freightiq")
    calls = []
    monkeypatch.setattr(repository_module, "load_freight_observations", lambda **kwargs: calls.append(kwargs) or records)
    snapshot = FreightRepository().load()
    assert snapshot.source == "postgresql"
    assert calls[0]["require_capesize"] is True
    assert "default_transaction_read_only=on" in calls[0]["database_url"]
    assert "statement_timeout=30000" in calls[0]["database_url"]
    assert records.equals(snapshot.frame)  # Source records were not changed.


def test_failure_is_sanitized_and_never_silently_falls_back(monkeypatch):
    def unavailable():
        raise RuntimeError("postgresql://private:secret@host/db")
    monkeypatch.setattr(repository_module, "read_only_dsn", unavailable)
    monkeypatch.setattr(repository_module, "load_research_observations", lambda: pytest.fail("Silent fallback"))
    with pytest.raises(FreightDataError) as error:
        FreightRepository().load()
    assert error.value.code == "DATABASE_UNAVAILABLE"
    assert "secret" not in str(error.value)


@pytest.mark.parametrize("damage", ["nan", "duplicate", "missing", "classification"])
def test_repository_rejects_bad_snapshots(monkeypatch, records, damage):
    if damage == "nan":
        records.loc[0, "freight_rate_usd_per_tonne"] = float("nan")
    elif damage == "duplicate":
        records.loc[1, "record_id"] = records.loc[0, "record_id"]
    elif damage == "missing":
        records = records.drop(columns="rate_unit")
    else:
        records.loc[0, "target_data_type"] = "observed"
    monkeypatch.setattr(repository_module, "load_research_observations", lambda: records)
    with pytest.raises(FreightDataError) as error:
        FreightRepository().load("research_csv")
    assert error.value.code == "DATA_VALIDATION_FAILED"


def test_read_api_contracts_status_codes_and_no_write_routes(service):
    app = create_app()
    app.dependency_overrides[get_overview_service] = lambda: service
    with TestClient(app) as client:
        root = "/api/v1/dashboard/overview"
        assert client.get(root).json()["kpis"]["average_freight_rate"] == 25
        assert client.get(root).headers["cache-control"] == "no-store"
        assert len(client.get(root + "/filters").json()["scenarios"]) == 2
        assert len(client.get(root + "/trends").json()["points"]) == 2
        assert client.get(root, params={"start_date": "invalid"}).status_code == 422
        assert client.get(root, params={"start_date": "2025-02-01", "end_date": "2025-01-01"}).status_code == 422
        assert client.get(root, params={"route_id": "HLD", "vessel_class": "Panamax"}).status_code == 422
        assert client.get(root, params={"source": "invented"}).status_code == 422
        assert client.post(root).status_code == 405
        assert client.get(root, params={"unexpected": "value"}).status_code == 422
        empty = client.get(root, params={"start_date": "2030-01-01"})
        assert empty.status_code == 200 and empty.json()["status"] == "empty"


def test_error_responses_do_not_expose_internal_diagnostics():
    class UnavailableService:
        def overview(self, query):
            raise FreightDataError("DATABASE_UNAVAILABLE", "Historical source unavailable.")
    app = create_app()
    app.dependency_overrides[get_overview_service] = UnavailableService
    with TestClient(app) as client:
        result = client.get("/api/v1/dashboard/overview")
        assert result.status_code == 503
        assert result.json() == {"detail": {"code": "DATABASE_UNAVAILABLE", "message": "Historical source unavailable."}}


def test_real_validated_csv_api_matches_independent_decimal_source_aggregation():
    import csv
    from FreightForcasting.freight_data import SCRIPTS, CANONICAL_SOURCE, CAPE_SOURCE

    # The application validates pinned files. Independently calculate from raw
    # decimal text, using neither the service's pandas means nor its selectors.
    rows = []
    for path in (SCRIPTS / CANONICAL_SOURCE, SCRIPTS / "capesize" / CAPE_SOURCE):
        with path.open(encoding="utf-8", newline="") as handle:
            rows.extend(csv.DictReader(handle))
    expected_mean = sum(Decimal(row["freight_rate_usd_per_tonne"]) for row in rows) / len(rows)
    with TestClient(create_app()) as client:
        result = client.get("/api/v1/dashboard/overview?source=research_csv")
        assert result.status_code == 200
        body = result.json()
        assert body["kpis"]["historical_observation_count"] == len(rows) == 21912
        assert body["kpis"]["supported_series_count"] == len({(row["route_id"], row["vessel_class"], row["commodity"]) for row in rows}) == 12
        assert Decimal(str(body["kpis"]["average_freight_rate"])) == pytest.approx(expected_mean, abs=Decimal("1e-10"))
        assert body["provenance"]["source"] == "research_csv"
        assert body["provenance"]["operational_ready"] is False
        assert body["kpis"]["latest_observation_date"] == "2025-12-31"
        trend = client.get("/api/v1/dashboard/overview/trends?source=research_csv").json()
        assert sum(point["observation_count"] for point in trend["points"]) == len(rows)
        jan = [row for row in rows if row["assessment_date"].startswith("2021-01")]
        jan_mean = sum(Decimal(row["freight_rate_usd_per_tonne"]) for row in jan) / len(jan)
        assert Decimal(str(trend["points"][0]["average_freight_rate"])) == pytest.approx(jan_mean, abs=Decimal("1e-10"))


def test_week_starts_monday_and_uses_available_observations(service):
    result = service.trends(OverviewQuery(granularity="week"))
    assert [(p.date.isoformat(), p.observation_count, p.average_freight_rate) for p in result.points] == [
        ("2024-12-30", 3, 20), ("2025-01-27", 1, 40)]
    assert all(p.bdi_proxy is None and p.bpi_proxy is None for p in result.points)


def test_cohort_coverage_and_missing_parcel_do_not_imply_a_match(service):
    cohorts = service.trends(OverviewQuery()).cohorts
    assert len(cohorts) == 2
    assert cohorts[0].dates_key != cohorts[1].dates_key
    assert [(c.observation_count, c.average_rate, c.minimum, c.maximum, c.cargo_tonnes) for c in cohorts] == [
        (2, 15, 10, 20, None), (2, 35, 30, 40, None)]


def test_repository_handles_valid_missing_and_malformed_cargo_payloads(monkeypatch, records):
    frame = records.copy()
    frame["raw_payload"] = [
        '{"cargo_quantity_tonnes": 50000}',
        'not-json',
        '{}',
        '{"cargo_quantity_tonnes": -5}',
    ]
    monkeypatch.setattr(repository_module, "load_research_observations", lambda: frame)
    loaded = FreightRepository().load("research_csv").frame
    assert loaded.loc[0, "cargo_tonnes"] == 50000.0
    assert pd.isna(loaded.loc[1, "cargo_tonnes"])
    assert pd.isna(loaded.loc[2, "cargo_tonnes"])
    assert pd.isna(loaded.loc[3, "cargo_tonnes"])


def test_bdi_bpi_daily_deduplication_and_conflict_rejection(records):
    class ProxyRepository:
        def __init__(self, df):
            self.df = df
        def load(self, source):
            return FreightSnapshot(self.df.copy(), source, datetime.now(timezone.utc), "b" * 64)

    ok_frame = records.copy()
    ok_frame["bdi_proxy_value"] = [100.0, 200.0, 200.0, 300.0]
    ok_frame["bpi_proxy_value"] = [50.0, 80.0, 80.0, 120.0]
    ok = OverviewService(ProxyRepository(ok_frame)).trends(OverviewQuery(granularity="month"))
    assert ok.points[0].bdi_proxy == pytest.approx(150.0)
    assert ok.points[0].bpi_proxy == pytest.approx(65.0)

    bad_frame = ok_frame.copy()
    bad_frame.loc[2, "bdi_proxy_value"] = 999.0
    with pytest.raises(FreightDataError, match="Conflicting BDI proxy values") as error:
        OverviewService(ProxyRepository(bad_frame)).trends(OverviewQuery(granularity="month"))
    assert error.value.status_code == 502
