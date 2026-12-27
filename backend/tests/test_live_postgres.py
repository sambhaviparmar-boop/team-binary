"""Optional live read-only integration; never provisions a database."""

import pytest
from fastapi.testclient import TestClient
import psycopg

from backend.app.database.freight_repository import read_only_dsn
from backend.app.main import create_app


def test_existing_database_to_api_matches_independent_sql():
    try:
        dsn = read_only_dsn()
    except Exception:
        pytest.skip("No existing DATABASE_URL configured; database flow remains blocked.")
    # Once configured, connection or validation failures should fail this test,
    # rather than being hidden as a skip or replaced by CSV data.
    with psycopg.connect(dsn, connect_timeout=5) as connection, connection.cursor() as cursor:
        cursor.execute("SHOW transaction_read_only")
        assert cursor.fetchone()[0] == "on"
        cursor.execute("SELECT count(*), avg(freight_rate_usd_per_tonne), count(DISTINCT (route_id,vessel_class,commodity)), min(assessment_date), max(assessment_date) FROM freight_observations")
        count, mean, series, start, end = cursor.fetchone()
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/dashboard/overview")
        assert response.status_code == 200
        body = response.json()
        assert body["provenance"]["source"] == "postgresql"
        assert body["kpis"]["historical_observation_count"] == count
        assert body["kpis"]["supported_series_count"] == series
        assert body["kpis"]["average_freight_rate"] == pytest.approx(float(mean), abs=1e-10)
        assert body["provenance"]["coverage_start"] == start.isoformat()
        assert body["provenance"]["coverage_end"] == end.isoformat()
