"""Verify and decode immutable Phase 4B publications without running inference."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import pandas as pd

from ..automation.config import GENERATOR_VERSION, PROVIDER_VERSION, WORKSPACE, scheduled_time
from ..automation.storage import FORECAST_FILES, ROLLING_COLUMNS, ForecastStorage, render_forecasts
from ..csv_provider import HistoricalCSVProvider
from ..forecast_contract import DataSource, RESEARCH_ONLY
from ..generate_extension import json_bytes
from ..inference import CALIBRATION_SHA, CALIBRATION_VERSION, MODEL_SHA, MODEL_VERSION, forecast_window, snapshot_checksum, validate_window
from ..provider import DAY, file_sha, object_sha, scenario_id
from .ledger_reader import ForecastIntegrityError, _capture_snapshot, read_snapshot, verified_forecast_files


QUANTILES = ("q10", "q50", "q90")


@dataclass(frozen=True)
class ForecastPublication:
    metadata: dict
    rows: tuple
    execution_digests: dict


def _time(value):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Forecast publication timestamps must include an offset.")
    return parsed


def publication_bytes(origin, records):
    """Rebuild both exports and the external manifest with the published order and types."""
    frame = pd.DataFrame.from_records(records, columns=ROLLING_COLUMNS)
    outputs = render_forecasts(frame, origin)
    digests = {name: sha256(data).hexdigest() for name, data in outputs.items()}
    body = {"origin": origin.isoformat(), "records": list(records), "files": digests}
    seal = object_sha(body)
    return outputs, json_bytes({"publication": body, "publication_sha256": seal}), seal


def archive_row(record, index):
    row = record.copy()
    for field in ("forecast_origin", "observation_cutoff", "target_date"):
        row[field] = date.fromisoformat(record[field])
    for field in ("scheduled_at", "generated_at_utc"):
        row[field] = _time(record[field])
    for field in QUANTILES:
        row[field] = Decimal(str(record[field]))
    return row | {"publication_run_id": UUID(hex=record["publication_run_id"]), "publication_index": index,
                  "row_sha256": object_sha(record), "published_payload": record}


def _publication_availability(origin, records, executions):
    key = UUID(hex=records[0]["publication_run_id"])
    runs = {row["run_id"]: row for row in executions}
    original = runs.get(key)
    generated = _time(records[0]["generated_at_utc"])
    if original is None or generated < original["started_at"]:
        raise ValueError("Forecast generation cannot be linked to its original execution.")
    if original["completed_at"] is not None and generated > original["completed_at"]:
        raise ValueError("Forecast generation follows its original run completion.")
    if any(row["simulated_execution"] != original["simulated_execution"] for row in records):
        raise ValueError("Forecast simulation state disagrees with the original execution.")

    candidates = []
    for run in executions:
        if run["completed_at"] is None or run["completed_at"] < generated:
            continue
        for event in run["payload"]["forecasts"]:
            if event["origin"] != origin.isoformat():
                continue
            if event["action"] == "published" and run["run_id"] == key and event["execution_kind"] == records[0]["execution_kind"]:
                candidates.append((run["completed_at"], run["run_id"], "original_run_completed"))
            elif event["action"] == "recovered":
                candidates.append((run["completed_at"], run["run_id"], "recovery_run_completed"))
    if not candidates:
        raise ValueError("No finalized publishing or recovery record establishes forecast availability.")
    available, available_run, basis = min(candidates)
    return key, available_run, available, basis


def _verify_batch(storage, origin, digest, snapshot, historical):
    _, source = storage._paths(origin)
    artifact = f"manifests/forecasts/{source.name}"
    try:
        raw = source.read_bytes()
    except OSError as exc:
        raise ForecastIntegrityError(origin, artifact) from exc
    if sha256(raw).hexdigest() != digest:
        raise ForecastIntegrityError(origin, artifact)
    seal = verified_forecast_files(storage, origin, raw)
    records = seal["publication"]["records"]
    if any(set(row) != set(ROLLING_COLUMNS) for row in records):
        raise ValueError("Forecast publication columns do not match Phase 4B.")
    _, cutoff, start = forecast_window(origin, origin - DAY)
    registry = historical.scenario_registry()
    original = historical.read_observations(start.date(), cutoff.date()).observations
    rolling = [row for row in snapshot.observations if start.date() <= row["assessment_date"] <= cutoff.date()]
    frame = pd.concat([original, pd.DataFrame.from_records(rolling)], ignore_index=True) if rolling else original
    input_sha = snapshot_checksum(validate_window(frame, start, cutoff, registry))
    fields = ("route_id", "vessel_class", "commodity", "origin_port", "destination_port")
    allowed = set(registry[list(fields)].itertuples(index=False, name=None))
    if {tuple(row[k] for k in fields) for row in records} != allowed:
        raise ValueError("Forecast scenarios and ports differ from the pinned registry.")

    shared = ("generated_at_utc", "publication_run_id", "execution_kind", "simulated_execution")
    constants = {
        "input_snapshot_checksum": input_sha, "model_version": MODEL_VERSION, "model_checksum": MODEL_SHA,
        "calibration_version": CALIBRATION_VERSION, "calibration_checksum": CALIBRATION_SHA,
        "data_source_classification": DataSource.OFFLINE.value, "data_provider_version": PROVIDER_VERSION,
        "generator_version": GENERATOR_VERSION, "forecast_status": RESEARCH_ONLY, "freight_rate_unit": "USD/DMT",
        "scheduled_at": scheduled_time(origin).isoformat(), "observation_cutoff": cutoff.date().isoformat(),
    }
    for row in records:
        key = tuple(row[k] for k in fields[:3])
        forecast_id = "FIQ-FORECAST-" + object_sha([
            DataSource.OFFLINE.value, PROVIDER_VERSION, row["forecast_origin"], row["observation_cutoff"],
            input_sha, MODEL_SHA, CALIBRATION_SHA, scenario_id(key), row["horizon_days"],
        ])
        if (any(row[key] != expected for key, expected in constants.items())
                or any(row[key] != records[0][key] for key in shared)
                or row["scenario_id"] != scenario_id(key) or row["forecast_id"] != forecast_id
                or type(row["raw_quantile_crossing"]) is not bool or type(row["simulated_execution"]) is not bool):
            raise ValueError("Forecast identity, point-in-time input, or frozen artifact provenance does not match.")

    run, proof_run, available, basis = _publication_availability(origin, records, snapshot.executions)
    outputs, manifest, seal_digest = publication_bytes(origin, records)
    if manifest != raw:
        raise ValueError("Original forecast manifest cannot be reproduced from its rows.")
    metadata = {
        "forecast_origin": origin, "publication_run_id": run, "availability_run_id": proof_run,
        "availability_basis": basis, "available_at": available, "manifest_sha256": digest,
        "seal_sha256": seal_digest, "csv_sha256": sha256(outputs["forecasts.csv"]).hexdigest(),
        "json_sha256": sha256(outputs["forecasts.json"]).hexdigest(),
        "configuration_sha256": snapshot.manifest["configuration_sha256"],
        "historical_boundary_sha256": snapshot.manifest["historical_boundary_sha256"],
    }
    digests = {row["run_id"]: row["payload_sha256"] for row in snapshot.executions
               if row["run_id"] in (run, proof_run)}
    return ForecastPublication(metadata, tuple(archive_row(row, index) for index, row in enumerate(records)), digests)


def read_synchronization_snapshot(workspace=WORKSPACE, *, now=None):
    """Capture observations, execution evidence and their finalized forecasts together."""
    historical = HistoricalCSVProvider()

    def finalized(storage, snapshot):
        publications = []
        for key, digest in sorted(snapshot.execution_manifest["forecast_manifest_sha256"].items()):
            origin = date.fromisoformat(key)
            try:
                publications.append(_verify_batch(storage, origin, digest, snapshot, historical))
            except ForecastIntegrityError:
                raise
            except (ValueError, TypeError, KeyError) as exc:
                raise ForecastIntegrityError(origin, f"manifests/forecasts/{origin}.json") from exc
        return tuple(publications)

    return _capture_snapshot(workspace, now=now, finalized_reader=finalized)


def read_forecast_publications(workspace=WORKSPACE, *, now=None):
    workspace = Path(workspace).resolve()
    historical = HistoricalCSVProvider()
    storage = ForecastStorage(workspace)
    for _ in range(3):
        snapshot = read_snapshot(workspace, now=now)
        digests = snapshot.execution_manifest["forecast_manifest_sha256"]
        try:
            listed = {path.stem: file_sha(path) for path in storage.manifests.glob("*.json")}
            if listed != digests:
                continue  # A seal may precede its publish event while a run is still active.
            publications = tuple(_verify_batch(storage, date.fromisoformat(origin), digest, snapshot, historical)
                                 for origin, digest in sorted(digests.items()))
            if {path.stem: file_sha(path) for path in storage.manifests.glob("*.json")} == digests:
                return publications
        except FileNotFoundError:
            continue
    raise ValueError("Could not obtain stable forecast seals with finalized publication evidence.")
