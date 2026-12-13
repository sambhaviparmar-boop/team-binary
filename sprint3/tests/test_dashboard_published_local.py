from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from sprint3.demo.demo_adapter import LocalPublishedProjection, published_catalog
from FreightForcasting.automation.config import LOCAL_ZONE


def publication(origin, available):
    return SimpleNamespace(metadata={"forecast_origin": origin, "available_at": available},
                           rows=({"observation_cutoff": origin - timedelta(days=1),
                                  "execution_kind": "RETROSPECTIVE_CATCH_UP"},))


def test_catalog_rejects_late_retroactive_availability():
    origin = date(2026, 1, 1)
    available = datetime(2026, 1, 2, 10, tzinfo=LOCAL_ZONE)
    with patch("sprint3.demo.demo_adapter.read_forecast_publications", return_value=[publication(origin, available)]):
        assert published_catalog()[0]["eligible"] is False


def test_projection_fails_closed_on_corruption_and_operational_request():
    projection = LocalPublishedProjection()
    args = dict(scenario=("AUS-HYD-PRD", "Panamax", "coking_coal"), origin=date(2026, 1, 1),
                horizon_days=30, planning_as_of=datetime(2026, 1, 1, 10, tzinfo=LOCAL_ZONE),
                mode="research")
    with patch("sprint3.demo.demo_adapter.read_forecast_publications", side_effect=ValueError("invalid seal")):
        with pytest.raises(ValueError, match="invalid seal"):
            projection.select(**args)
    with pytest.raises(ValueError, match="operational"):
        projection.select(**(args | {"mode": "operational"}))


def test_database_source_does_not_fall_back_to_local():
    with patch("sprint3.demo.demo_adapter.research_projection", side_effect=OSError("database unavailable")), \
         patch("sprint3.demo.demo_adapter.read_forecast_publications") as local:
        with pytest.raises(OSError, match="database unavailable"):
            published_catalog("published_database")
        local.assert_not_called()
