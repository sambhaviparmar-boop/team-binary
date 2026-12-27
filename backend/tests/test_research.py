"""Explicit synthetic contract fixtures; never initialize a ledger or database."""

from copy import deepcopy
from datetime import datetime, timezone

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from backend.app.api.routes.research import get_research_service
from backend.app.database.freight_repository import FreightDataError
from backend.app.database.research_repository import ResearchUnavailable
from backend.app.main import create_app
from backend.app.schemas.research import ResearchQuery
from backend.app.services.research import ResearchService
from backend.app.services.research_selection import eligible_forecasts


@pytest.fixture
def raw():
    scenarios = [dict(route_id="HLD", vessel_class="Handymax", commodity="thermal_coal", origin_port="Hay Point", destination_port="Haldia"),
                 dict(route_id="PRD", vessel_class="Capesize", commodity="coking_coal", origin_port="Hay Point", destination_port="Paradip")]
    observations = [scenario | dict(assessment_date=day, rate=str(rate), available_at="2026-12-12T19:00:00+00:00")
                    for day in ("2026-12-11", "2026-12-12") for scenario, rate in zip(scenarios, (10, 30))]
    forecasts = [scenario | dict(forecast_id="test-" + scenario["route_id"], forecast_origin="2026-12-13", observation_cutoff="2026-12-12",
        target_date="2027-01-12", horizon_days=30, q10="8", q50="12", q90="16", available_at="2026-12-12T19:00:00+00:00",
        generated_at_utc="2026-12-12T18:59:00+00:00", availability_basis="original_run_completed", manifest_sha256="a" * 64,
        model_version="synthetic-test-model", model_checksum="b" * 64, calibration_checksum="c" * 64,
        input_snapshot_checksum="d" * 64, execution_kind="MANUAL") for scenario in scenarios]
    return dict(revision="test-only", manifest_sha256="e" * 64, observations=observations, forecasts=forecasts,
                projection_verified_ids=[row["forecast_id"] for row in forecasts], schedulers=[dict(name="publisher", configured_local_time="00:15", status="not_running")],
                health=dict(state="STALE", database_connectivity="available", last_successful_synchronization="2026-12-12T19:05:00+00:00",
                    latest_synchronized_observation_date="2026-12-12", latest_archived_forecast_origin="2026-12-13"), warnings=[])


def service(raw):
    class Repository:
        def load(self, query):
            return deepcopy(raw)
    return ResearchService(Repository())


def test_actual_counts_and_latest_day_mean_are_not_forced_to_benchmark(raw):
    result = service(raw).overview(ResearchQuery())
    assert result.coverage.observation_count == 4
    assert result.coverage.supported_series_count == 2
    assert result.latest_freight_rate == 20
    assert result.latest_observation_date.isoformat() == "2026-12-12"
    assert result.classification == "RESEARCH_ONLY_UNAPPROVED_SIMULATION"
    assert result.operational_ready is False
    assert result.stale and result.forecast_status == "archived"
    assert not result.forecasts[0].current_planning_eligible
    assert all(row.projection_verified for row in result.forecasts)


def test_point_in_time_blocks_both_unavailable_and_future_observations(raw):
    raw["observations"].append(raw["observations"][0] | dict(assessment_date="2026-12-20", available_at="2026-12-12T19:00:00+00:00"))
    before = service(raw).overview(ResearchQuery(decision_cutoff="2026-12-12T18:00:00Z"))
    assert before.status == "empty" and before.coverage.observation_count == 0
    assert not before.observations and not before.forecasts
    after = service(raw).overview(ResearchQuery(decision_cutoff="2026-12-13T01:00:00Z"))
    assert after.coverage.observation_count == 4
    assert all(row.date.isoformat() <= "2026-12-12" for row in after.trend)
    assert after.forecasts[0].current_planning_eligible


def test_forecast_availability_not_generation_determines_eligibility(raw):
    assert eligible_forecasts(raw["forecasts"], datetime(2026, 12, 12, 18, 59, 30, tzinfo=timezone.utc)) == []


def test_late_catch_up_publication_never_becomes_on_time_when_clock_advances(raw):
    late = [row | dict(forecast_origin="2026-12-10", execution_kind="RETROSPECTIVE_CATCH_UP") for row in raw["forecasts"]]
    assert eligible_forecasts(late, datetime(2026, 12, 20, tzinfo=timezone.utc)) == []
    raw["forecasts"] = late
    assert service(raw).overview(ResearchQuery()).forecasts == []
    with pytest.raises(FreightDataError) as error:
        service(raw).overview(ResearchQuery(origin="2026-12-10", decision_cutoff="2026-12-10T12:00:00Z"))
    assert error.value.code == "PUBLICATION_INELIGIBLE"


def test_complete_scenario_intersection_and_empty_date_range(raw):
    with pytest.raises(FreightDataError) as error:
        service(raw).overview(ResearchQuery(route_id="HLD", vessel_class="Capesize"))
    assert error.value.code == "UNSUPPORTED_SCENARIO"
    result = service(raw).overview(ResearchQuery(route_id="HLD", vessel_class="Handymax", commodity="thermal_coal"))
    assert result.latest_freight_rate == 10 and len(result.forecasts) == 1
    empty = service(raw).overview(ResearchQuery(start_date="2027-01-01"))
    assert empty.status == "empty" and empty.latest_freight_rate is None


@pytest.mark.parametrize("code", ["RESEARCH_LEDGER_MISSING", "RESEARCH_ARTIFACT_MISSING", "RESEARCH_CONFIGURATION_INACCESSIBLE", "RESEARCH_INTEGRITY_UNAVAILABLE"])
def test_missing_or_invalid_evidence_fails_closed_without_fallback(code):
    class Missing:
        def load(self, query):
            raise ResearchUnavailable(code)
    result = ResearchService(Missing()).overview(ResearchQuery())
    assert result.status == "unavailable"
    assert not result.observations and not result.forecasts and not result.trend
    assert code in result.warnings


def test_failed_database_projection_withholds_forecasts_and_reports_health(raw):
    raw["projection_verified_ids"] = []
    raw["health"] = dict(state="UNAVAILABLE", database_connectivity="unavailable")
    result = service(raw).overview(ResearchQuery())
    assert result.latest_freight_rate == 20  # Explicit authenticated ledger source.
    assert result.forecasts == [] and result.forecast_status == "unavailable"
    assert result.pipeline.state == "UNAVAILABLE"


@pytest.mark.parametrize("query", [dict(decision_cutoff="2099-01-01T00:00:00Z"), dict(decision_cutoff="2026-12-13T01:00:00"),
    dict(origin="2026-12-10", decision_cutoff="2026-12-13T01:00:00Z"), dict(horizon_days=7), dict(start_date="2026-12-13", end_date="2026-12-12")])
def test_invalid_cutoffs_horizons_and_dates_rejected(query):
    with pytest.raises(ValidationError):
        ResearchQuery(**query)


def test_additive_routes_keep_historical_contract_and_read_only_boundary(raw):
    app = create_app()
    app.dependency_overrides[get_research_service] = lambda: service(raw)
    with TestClient(app) as client:
        root = "/api/v1/dashboard/overview"
        sources = client.get(root + "/sources")
        assert sources.status_code == 200
        assert [row["id"] for row in sources.json()["sources"]] == ["postgresql", "research_csv", "rolling_research"]
        for suffix in ("", "/observations", "/coverage", "/forecasts", "/health"):
            response = client.get(root + "/research" + suffix)
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
            assert response.json()["source"] == "rolling_research"
        assert client.post(root + "/research").status_code == 405
        assert client.get(root, params=dict(source="rolling_research")).status_code == 422
        assert client.get(root + "/research", params=dict(route_id="HLD", vessel_class="Capesize")).status_code == 422
        assert client.get(root + "/research", params=dict(unexpected="x")).status_code == 422
