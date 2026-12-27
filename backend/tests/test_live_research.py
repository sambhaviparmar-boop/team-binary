"""Optional live read-only acceptance; no provisioning, inference or sync."""

from datetime import datetime, timezone

from dotenv import dotenv_values
from fastapi.testclient import TestClient
import pytest

from backend.app.database.research_repository import research_root
from backend.app.main import create_app
from FreightForcasting.simulated_live.database.connection import ResearchTarget


def test_existing_authenticated_research_matches_independent_read_only_sql():
    root = research_root()
    if root is None:
        pytest.skip("Existing research workspace is not configured; no replacement evidence generated.")
    values = dotenv_values(root / ".env.research", interpolate=False)
    target = ResearchTarget(*(values.get(key, "") for key in ("FREIGHTIQ_RESEARCH_HEALTH_URL", "FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID", "FREIGHTIQ_CANONICAL_SYSTEM_ID")))
    with target.connect(read_only_role=True) as connection, connection.transaction():
        connection.execute("SET TRANSACTION READ ONLY")
        count, series, routes, start, end = connection.execute("SELECT count(*),count(DISTINCT (route_id,vessel_class,commodity)),count(DISTINCT route_id),min(assessment_date),max(assessment_date) FROM research.synthetic_freight_observations").fetchone()
        rate = connection.execute("SELECT avg(freight_rate_usd_per_tonne) FROM research.synthetic_freight_observations WHERE assessment_date=%s", (end,)).fetchone()[0]
        eligible_origin = connection.execute("SELECT max(forecast_origin) FROM research.forecast_archive_runs WHERE status='success' AND available_at <= now() AND (available_at AT TIME ZONE 'Asia/Kolkata')::date <= forecast_origin").fetchone()[0]
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/dashboard/overview/research")
        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "rolling_research" and body["integrity"] == "verified"
        assert body["classification"] == "RESEARCH_ONLY_UNAPPROVED_SIMULATION"
        assert body["coverage"]["observation_count"] == count
        assert body["coverage"]["supported_series_count"] == series
        assert body["coverage"]["route_count"] == routes
        assert body["coverage"]["start"] == start.isoformat()
        assert body["latest_observation_date"] == end.isoformat()
        assert body["latest_freight_rate"] == pytest.approx(float(rate), abs=1e-10)
        assert body["forecasts"] and all(row["forecast_origin"] == eligible_origin.isoformat() and row["projection_verified"] for row in body["forecasts"])
        assert all(datetime.fromisoformat(row["available_at"]) <= datetime.fromisoformat(row["eligibility_cutoff"]) <= datetime.now(timezone.utc) for row in body["forecasts"])
