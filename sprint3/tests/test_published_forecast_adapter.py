"""Contracts and end-to-end checks for verified published forecast consumption."""

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import json
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator
from psycopg import errors

from FreightForcasting.simulated_live.database.forecast_ledger_reader import read_forecast_publications
from FreightForcasting.simulated_live.database.forecast_sync import archive_connection
from FreightForcasting.simulated_live.forecast_contract import RESEARCH_ONLY
from sprint3.optimization.freight_forecasting.published_forecast_adapter import PublishedForecastAdapter
from sprint3.optimization.cost_and_uncertainty.scenario_generator import generate_three_point_freight_scenarios
from sprint3.validation.published_forecast_procurement_demo import SCENARIO, replay
from FreightForcasting.automation.config import LOCAL_ZONE


@pytest.fixture(scope="module")
def publication():
    # Resolve evidence at test execution so collection works on a clean clone.
    eligible = [
        batch for batch in read_forecast_publications()
        if batch.metadata["available_at"].astimezone(LOCAL_ZONE).date() == batch.metadata["forecast_origin"]
        and batch.metadata["available_at"] <= datetime.now(timezone.utc)
    ]
    assert eligible, "A verified same-day research publication is required for this integration suite."
    return max(eligible, key=lambda batch: batch.metadata["forecast_origin"])


@pytest.fixture
def published_request(publication):
    return {"scenario": SCENARIO, "origin": publication.metadata["forecast_origin"],
            "planning_as_of": publication.metadata["available_at"], "mode": "research"}


@pytest.fixture
def model_calls_forbidden(monkeypatch):
    from lightgbm import Booster
    from FreightForcasting.forecast_inference import ForecastInference
    from FreightForcasting.simulated_live.inference import DateIndependentInference
    from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter

    def forbidden(*args, **kwargs):
        pytest.fail("Archived forecast consumption attempted model loading or inference.")

    monkeypatch.setattr("joblib.load", forbidden)
    read_bytes = Path.read_bytes

    def guard_artifact_reads(path):
        if path.suffix == ".joblib" or path.name.endswith(".interval_calibration.json"):
            forbidden()
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", guard_artifact_reads)
    monkeypatch.setattr(Booster, "__init__", forbidden)
    monkeypatch.setattr(Booster, "predict", forbidden)
    monkeypatch.setattr(ForecastInference, "__init__", forbidden)
    monkeypatch.setattr(ForecastInference, "predict_history", forbidden)
    monkeypatch.setattr(ForecastInference, "predict", forbidden)
    monkeypatch.setattr(DateIndependentInference, "__init__", forbidden)
    monkeypatch.setattr(FrozenForecastAdapter, "__init__", forbidden)


def test_archive_is_lossless_and_read_only(publication, model_calls_forbidden, published_request):
    adapter = PublishedForecastAdapter.from_environment()
    pair = adapter.select_pair(**published_request)
    assert [forecast.horizon_days for forecast in pair] == [30, 60]
    expected = {
        row["horizon_days"]: row for row in publication.rows
        if (row["route_id"], row["vessel_class"], row["commodity"]) == SCENARIO
    }
    for forecast in pair:
        row = expected[forecast.horizon_days]
        evidence = forecast.recommendation_evidence()
        assert forecast.scenario == SCENARIO
        for name in (
            "forecast_id", "scenario_id", "origin_port", "destination_port", "observation_cutoff",
            "target_date", "model_version", "model_checksum", "calibration_version", "calibration_checksum",
            "input_snapshot_checksum", "publication_run_id", "raw_quantile_crossing", "forecast_status",
        ):
            assert getattr(forecast, name) == row[name]
        for name in ("q10", "q50", "q90"):
            assert getattr(forecast, name).as_tuple() == row[name].as_tuple()
            assert evidence[name] == str(row[name])
        assert forecast.available_at == publication.metadata["available_at"]
        assert forecast.availability_basis == publication.metadata["availability_basis"]
        assert forecast.manifest_sha256 == publication.metadata["manifest_sha256"]
        assert forecast.raw_endpoints_available is False
        assert not {"q10_raw", "q50_raw", "q90_raw", "feature_contract_sha256"} & evidence.keys()
        with pytest.raises(FrozenInstanceError):
            forecast.q50 = Decimal("1")
    with archive_connection(adapter._projection.target, writer=False) as connection:
        with pytest.raises(errors.InsufficientPrivilege):
            connection.execute("SELECT * FROM research.freight_forecasts")
        assert connection.execute("SHOW transaction_read_only").fetchone() == ("on",)
        assert connection.execute(
            "SELECT has_table_privilege('research.sprint3_forecast_projection', 'DELETE')"
        ).fetchone() == (False,)
        with pytest.raises((
            errors.InsufficientPrivilege, errors.ReadOnlySqlTransaction, errors.ObjectNotInPrerequisiteState,
        )):
            connection.execute("DELETE FROM research.sprint3_forecast_projection")


def test_projection_rejects_the_instant_before_availability(publication, model_calls_forbidden, published_request):
    adapter = PublishedForecastAdapter.from_environment()
    bound = publication.metadata["available_at"]
    with pytest.raises(ValueError, match="No verified publication"):
        adapter.select_pair(**(published_request | {"planning_as_of": bound - timedelta(microseconds=1)}))
    assert adapter.select_pair(**(published_request | {"planning_as_of": bound}))[0].available_at == bound


@pytest.mark.parametrize(("changes", "message"), [
    ({"mode": "operational"}, "operational"),
    ({"require_raw": True}, "Raw quantile"),
    ("stale_origin", "stale"),
    ("naive", "offset-aware"),
    ({"scenario": ("AUS-HYD-HLD", "Capesize", "thermal_coal")}, "Unsupported"),
    ({"scenario": ("AUS-HYD-DHAMRA", "Panamax", "thermal_coal")}, "Unsupported"),
    ("absent", "No verified publication"),
])
def test_rejects_ineligible_requests(changes, message, model_calls_forbidden, published_request):
    planning = published_request["planning_as_of"]
    if changes == "stale_origin":
        changes = {"origin": published_request["origin"] - timedelta(days=1)}
    elif changes == "naive":
        changes = {"planning_as_of": planning.replace(tzinfo=None)}
    elif changes == "absent":
        # A fixed lookback can hit a valid publication as the ledger grows.
        earliest = min(batch.metadata["forecast_origin"] for batch in read_forecast_publications())
        origin = earliest - timedelta(days=1)
        changes = {"origin": origin, "planning_as_of": datetime.combine(origin, datetime.min.time(), LOCAL_ZONE)}
    with pytest.raises(ValueError, match=message):
        PublishedForecastAdapter.from_environment().select_pair(**(published_request | changes))


def test_future_request_stops_before_projection(model_calls_forbidden, published_request):
    class FailProjection:
        def select(self, **kwargs):
            pytest.fail("Future request accessed the projection.")

    future = datetime.now(timezone.utc) + timedelta(days=2)
    with pytest.raises(ValueError, match="Future planning timestamps"):
        PublishedForecastAdapter(FailProjection()).select_pair(
            **(published_request | {"origin": future.date(), "planning_as_of": future})
        )


@pytest.fixture
def projected_rows(publication):
    return {
        row["horizon_days"]: row | publication.metadata | {
            "currency": "USD", "raw_endpoints_available": False,
        }
        for row in publication.rows
        if (row["route_id"], row["vessel_class"], row["commodity"]) == SCENARIO
    }


class FixtureProjection:
    def __init__(self, rows):
        self.rows = rows

    def select(self, *, horizon_days, **kwargs):
        return self.rows[horizon_days]


@pytest.mark.parametrize(("change", "message"), [
    ({"q10": Decimal("NaN")}, "finite"),
    ({"q10": Decimal("-1")}, "positive"),
    ({"q90": Decimal("Infinity")}, "finite"),
    ({"q90": Decimal("1")}, "ordered"),
    ({"q50": 19.0}, "Decimal"),
    ({"model_checksum": "1" * 64}, "frozen model"),
    ({"calibration_checksum": "1" * 64}, "frozen calibration"),
    ({"input_snapshot_checksum": "1" * 64}, "sealed identity"),
    ({"manifest_sha256": "invalid"}, "provenance"),
    ({"manifest_sha256": "1" * 64}, "same verified publication"),
    ({"forecast_status": "approved"}, "provenance"),
    ({"raw_endpoints_available": True}, "raw endpoint status"),
])
def test_tampered_projection_values_are_rejected(projected_rows, change, message, model_calls_forbidden, published_request):
    projected_rows[60].update(change)
    with pytest.raises(ValueError, match=message):
        PublishedForecastAdapter(FixtureProjection(projected_rows)).select_pair(**published_request)


def test_incomplete_projection_fails_closed(projected_rows, model_calls_forbidden, published_request):
    del projected_rows[60]["publication_run_id"]
    with pytest.raises(ValueError, match="incomplete publication"):
        PublishedForecastAdapter(FixtureProjection(projected_rows)).select_pair(**published_request)


def test_retrospective_recovery_waits_for_verified_completion(projected_rows, model_calls_forbidden, published_request):
    bound = published_request["planning_as_of"] + timedelta(seconds=1)
    for row in projected_rows.values():
        row.update(availability_basis="recovery_run_completed", available_at=bound,
                   execution_kind="RETROSPECTIVE_CATCH_UP")
    adapter = PublishedForecastAdapter(FixtureProjection(projected_rows))
    with pytest.raises(ValueError, match="unavailable publication"):
        adapter.select_pair(**(published_request | {"planning_as_of": bound - timedelta(microseconds=1)}))
    assert adapter.select_pair(**(published_request | {"planning_as_of": bound}))[1].available_at == bound


def test_scenario_generator_rejects_invalid_structural_forecast(projected_rows, model_calls_forbidden, published_request):
    forecast = PublishedForecastAdapter(FixtureProjection(projected_rows)).select_pair(**published_request)[0]

    shared = (
        "route_id", "vessel_class", "commodity", "as_of_date", "target_date", "horizon_days",
        "q10_calibrated", "q90_calibrated", "rate_unit", "currency", "model_identifier",
        "model_sha256", "observation_source",
    )
    invalid = SimpleNamespace(q50=Decimal("Infinity"), **{name: getattr(forecast, name) for name in shared})
    with pytest.raises(ValueError, match="finite"):
        generate_three_point_freight_scenarios(invalid)


@pytest.mark.parametrize(("vessel_class", "status"), [("Capesize", "INFEASIBLE"), ("Panamax", "OPTIMAL")])
def test_archive_to_procurement_and_oracle(vessel_class, status, model_calls_forbidden, published_request):
    adapter = PublishedForecastAdapter.from_environment()
    outcome = replay(adapter, vessel_class=vessel_class, planning_as_of=published_request["planning_as_of"])
    assert outcome["solver"]["status"].upper() == status
    assert outcome["oracle"]["verified"]
    assert len(outcome["booking_options"]) == 3
    response = outcome["recommendation"]
    schema = Path("sprint3/contracts/optimization_response.schema.json")
    Draft202012Validator(json.loads(schema.read_text(encoding="utf-8"))).validate(response)
    assert response["operational_ready"] is False
    assert {"classification": RESEARCH_ONLY} in response["data_provenance"]
    forecasts = response["forecast_distributions"]
    assert {row["horizon_days"] for row in forecasts} == {30, 60}
    assert len(forecasts) == len({row["forecast_id"] for row in forecasts}) == 2
    assert all(row["forecast_status"] == RESEARCH_ONLY and isinstance(row["q50"], str) for row in forecasts)
    if status == "OPTIMAL":
        assert outcome["solver"]["version"]
        assert response["selected_plan"]
        assert outcome["solver"]["objective_usd"] == pytest.approx(outcome["oracle"]["objective_usd"])
    else:
        assert response["selected_plan"] is None
        assert any("beam" in reason.lower() for reason in outcome["physical"]["rejections"])
    again = replay(adapter, vessel_class=vessel_class, planning_as_of=published_request["planning_as_of"])
    # The response builder stamps wall-clock creation time on each replay.
    for result in (outcome, again):
        result["recommendation"].pop("generated_at")
    assert outcome == again
