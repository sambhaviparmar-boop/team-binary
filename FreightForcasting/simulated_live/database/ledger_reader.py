"""Read verified rolling V2 publications without taking the writer's file lock."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from uuid import UUID

from ..automation.config import FROZEN, FROZEN_END, GENERATOR_VERSION, LOCAL_ZONE, WORKSPACE
from ..automation.observations import ObservationLedger, build_generator
from ..automation.storage import ForecastStorage
from ..forecast_contract import RESEARCH_ONLY
from ..generate_extension import (
    CHECKPOINT_NAME, CSV_NAME, MANIFEST_NAME, committed_prefix, last_levels, read_commitments, read_observations,
)
from ..provider import DAY, PROXIES, RATE, UNRESOLVED, completed_day, object_sha, read_json
from ..validate_extension import validate_observations


NUMERIC = (RATE, "route_distance_nm", *PROXIES)


@dataclass(frozen=True)
class LedgerSnapshot:
    revision: str
    manifest: dict
    manifest_digest: str
    observations: tuple
    executions: tuple
    execution_manifest: dict


def _watch(ledger, forecasts):
    workspace = ledger.pointer.parent.parent
    if any(path.resolve() != path for path in (ledger.pointer, forecasts.batches, forecasts.manifests, workspace / "logs")):
        raise ValueError("Publication paths must stay inside the research ledger.")
    paths = [ledger.pointer, workspace / "state/workspace.json",
             *sorted((workspace / "logs").glob("*.json")), *sorted(forecasts.manifests.glob("*.json"))]
    if any(path.resolve() != path for path in paths):
        raise ValueError("Ledger publication files must be inside the research workspace.")
    return {path: path.read_bytes() for path in paths}


def _observations(ledger, watched, now):
    state = ledger.current()
    if state != json.loads(watched[ledger.pointer]):
        raise FileNotFoundError("Observation pointer changed during acquisition.")
    path = ledger.directory(state)
    if any((path / name).resolve() != path / name for name in state["hashes"]):
        raise ValueError("Observation artifact paths must stay inside the committed revision.")
    if ledger.missing_or_invalid(state):
        raise ValueError("Committed observation revision is incomplete or corrupt.")
    end = date.fromisoformat(state["through"])
    provider = build_generator()  # Uses the existing pinned V2 inputs; does not generate observations.
    expected = {
        "generator_version": GENERATOR_VERSION, "configuration_sha256": provider.config_sha,
        "historical_boundary_sha256": provider.boundary_sha, "classification": "synthetic",
        "scenarios": len(provider.scenarios), "first_observation_date": provider.first_date.isoformat(),
        "last_observation_date": state["through"], "freight_rows": state["rows"],
        "observation_days": (end - provider.first_date).days + 1,
        "historical_rows": provider.boundary["historical_observations"],
        "combined_freight_rows": provider.boundary["historical_observations"] + state["rows"],
        "timezone": LOCAL_ZONE.key, "numpy_version": provider.config["numpy_version"], "csv": CSV_NAME,
        "checkpoint_sha256": state["hashes"][CHECKPOINT_NAME], "csv_sha256": state["hashes"][CSV_NAME],
    }
    manifest_bytes = (path / MANIFEST_NAME).read_bytes()
    digest = sha256(manifest_bytes).hexdigest()
    manifest = json.loads(manifest_bytes)
    if digest != state["hashes"][MANIFEST_NAME] or any(manifest.get(k) != v for k, v in expected.items()):
        raise ValueError("Observation manifest does not match the pinned V2 publication.")
    rows = read_observations(path / CSV_NAME)
    if len(rows) != state["rows"]:
        raise ValueError("Observation CSV row count differs from the committed revision.")
    for through, commitment in read_commitments(path, provider, completed_day(LOCAL_ZONE.key, now)):
        if through != end or commitment["csv_sha256"] != state["hashes"][CSV_NAME]:
            raise ValueError("Checkpoint and manifest do not describe the same observation revision.")
        committed_prefix(rows, through, commitment)
        if "levels" in commitment and commitment["levels"] != last_levels(rows, len(provider.scenarios)):
            raise ValueError("Observation checkpoint does not match committed closing levels.")
    committed_prefix(rows, FROZEN_END, read_json(FROZEN / MANIFEST_NAME))
    validate_observations(rows, provider, end)
    if ledger.missing_or_invalid(state):
        raise ValueError("Observation artifacts changed during snapshot validation.")
    values = []
    for row in rows:
        payload = json.loads(row["raw_payload"])
        item = {k: v for k, v in row.items() if k not in UNRESOLVED}
        numeric = {key: Decimal(row[key]) for key in NUMERIC}
        if any(not value.is_finite() or value <= 0 for value in numeric.values()):
            raise ValueError("Observation amounts and proxies must be positive and finite.")
        item.update(numeric)
        item.update({k: payload[k] for k in (
            "generator_version", "configuration_sha256", "historical_boundary_sha256", "generation_lineage",
        )})
        item.update(assessment_date=date.fromisoformat(row["assessment_date"]), scenario_id=payload["scenario_identity"],
                    extreme_flag=row["extreme_flag"] == "t", raw_payload=payload, row_sha256=object_sha(row))
        values.append(item)
    return state["revision"], manifest, digest, tuple(values)


def _time(value):
    timestamp = datetime.fromisoformat(value)
    if timestamp.utcoffset() is None:
        raise ValueError("Execution timestamps must include an offset.")
    return timestamp


def _execution(run):
    start = _time(run["started_at_utc"])
    end = None if run["status"] == "running" else _time(run["completed_at_utc"])
    cutoff = date.fromisoformat(run["observation_date"])
    origin = date.fromisoformat(run["forecast_origin"])
    run_id = UUID(hex=run["run_id"])
    retry = UUID(hex=run["retry_of"]) if run["retry_of"] is not None else None
    if (end is not None and end < start or run["status"] == "running" and "completed_at_utc" in run
            or origin - cutoff != DAY or not origin.isoformat() == run["forecast_origin"]
            or not cutoff.isoformat() == run["observation_date"] or run_id == retry
            or run["generator_version"] != GENERATOR_VERSION or run["forecast_status"] != RESEARCH_ONLY
            or run["validation_status"] not in ("pending", "structural_pass", "failed")
            or type(run["simulated_execution"]) is not bool
            or any(not isinstance(run[k], str) or not run[k].strip() for k in ("trigger", "model_version"))
            or any(type(run[k]) is not int or run[k] < 0 for k in ("generated_observations", "forecast_rows"))):
        raise ValueError("Execution record has invalid timestamps, counts or research provenance.")
    fields = ("trigger", "status", "generated_observations", "forecast_rows", "model_version",
              "generator_version", "validation_status", "forecast_status", "simulated_execution")
    return {**{k: run[k] for k in fields}, "run_id": run_id, "retry_of": retry, "started_at": start,
            "completed_at": end, "scheduled_at": _time(run["scheduled_at"]), "observation_cutoff": cutoff,
            "forecast_origin": origin, "payload": run, "payload_sha256": object_sha(run)}


class ForecastIntegrityError(ValueError):
    def __init__(self, origin, artifact):
        self.origin = origin.isoformat()
        self.artifact = artifact
        super().__init__(f"Finalized forecast integrity verification failed for {self.origin}: {artifact}.")


def verified_forecast_files(forecasts, origin, manifest_bytes):
    """Authenticate the seal, its local copy and the exact published exports."""
    folder, path = forecasts._paths(origin)
    label = "manifests/forecasts/" + path.name
    try:
        seal, outputs = forecasts._verified_publication(path, origin)
        if path.read_bytes() != manifest_bytes or json.loads(manifest_bytes) != seal:
            raise ForecastIntegrityError(origin, label)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        raise ForecastIntegrityError(origin, label) from exc
    for name, expected in {"publication.json": manifest_bytes, **outputs}.items():
        artifact = folder / name
        try:
            valid = artifact.resolve() == artifact and artifact.read_bytes() == expected
        except OSError:
            valid = False
        if not valid:
            raise ForecastIntegrityError(origin, f"forecasts/{origin}/{name}")
    return seal


def _executions(forecasts, watched, through, simulated, *, finalized_only):
    runs, publications = {}, {}
    for path, raw in watched.items():
        if path.parent.name == "logs":
            run = json.loads(raw)
            if (UUID(hex=run["run_id"]).hex != path.stem or run["run_id"] != path.stem
                    or run["status"] not in ("running", "success", "failed")
                    or run["simulated_execution"] is not simulated):
                raise ValueError("Execution record filename, state or workspace mode is invalid.")
            runs[path.stem] = run

    finalized = {event["origin"] for run in runs.values() if run["status"] != "running"
                 for event in run["forecasts"]}
    for path, raw in watched.items():
        if path.parent != forecasts.manifests or (finalized_only and path.stem not in finalized):
            continue
        origin = date.fromisoformat(path.stem)
        if origin - DAY > through:
            raise ForecastIntegrityError(origin, "observation coverage")
        publication = verified_forecast_files(forecasts, origin, raw)
        publications[path.stem] = publication["publication"]["records"], sha256(raw).hexdigest()

    # A still-running record is mutable. Include it only when a finalized retry proves it was interrupted.
    eligible = {key for key, run in runs.items() if run["status"] != "running"}
    pending = list(eligible)
    while pending:
        previous = runs[pending.pop()]["retry_of"]
        if previous in runs and previous not in eligible:
            eligible.add(previous)
            pending.append(previous)

    results, linked = [], {}
    for key in sorted(eligible):
        run = runs[key]
        values = _execution(run)
        own_origins = set()
        for event in run["forecasts"]:
            if finalized_only and values["completed_at"] is None:
                continue
            origin, action = event["origin"], event["action"]
            if not isinstance(origin, str) or origin in own_origins or action not in ("published", "recovered"):
                raise ValueError("Execution record references an invalid forecast publication.")
            if origin not in publications:
                parsed = date.fromisoformat(origin)
                raise ForecastIntegrityError(parsed, f"manifests/forecasts/{parsed}.json")
            own_origins.add(origin)
            rows, digest = publications[origin]
            if event["rows"] != len(rows):
                raise ValueError("Execution event count disagrees with the verified forecast publication.")
            if action == "published" and any(
                row["publication_run_id"] != key or row["execution_kind"] != event["execution_kind"]
                or row["simulated_execution"] is not simulated for row in rows
            ):
                raise ValueError("Forecast manifest provenance disagrees with its original execution.")
            linked[origin] = digest
        if (sum(event["rows"] for event in run["forecasts"] if event["action"] == "published") != run["forecast_rows"]
                or sum(event["rows"] for event in run["observations"]) != run["generated_observations"]):
            raise ValueError("Execution counters disagree with their original events.")
        results.append(values)
    return tuple(results), {"records": [[r["run_id"].hex, r["payload_sha256"]] for r in results],
                            "forecast_manifest_sha256": linked}


def read_snapshot(workspace=WORKSPACE, *, now=None):
    return _capture_snapshot(workspace, now=now)


def _capture_snapshot(workspace, *, now=None, finalized_reader=None):
    ledger = ObservationLedger(Path(workspace).resolve())
    forecasts = ForecastStorage(Path(workspace).resolve())
    for _ in range(3):
        watched = None
        try:
            watched = _watch(ledger, forecasts)
            mode = json.loads(watched[ledger.pointer.parent / "workspace.json"])
            if mode.get("generator_version") != GENERATOR_VERSION or type(mode.get("simulated")) is not bool:
                raise ValueError("Workspace is not a rolling V2 ledger.")
            revision, manifest, digest, observations = _observations(ledger, watched, now)
            executions, evidence = _executions(
                forecasts, watched, observations[-1]["assessment_date"], mode["simulated"],
                finalized_only=finalized_reader is not None,
            )
            snapshot = LedgerSnapshot(revision, manifest, digest, observations, executions, evidence)
            result = snapshot if finalized_reader is None else (snapshot, finalized_reader(forecasts, snapshot))
            if watched == _watch(ledger, forecasts):
                return result
        except FileNotFoundError:
            continue  # A publisher can swap the pointer and retire the old revision between reads.
        except (ValueError, TypeError, KeyError) as exc:
            try:
                changed = watched is not None and watched != _watch(ledger, forecasts)
            except FileNotFoundError:
                continue
            if not changed:
                if isinstance(exc, ValueError):
                    raise
                raise ValueError("Invalid rolling ledger publication metadata.") from exc
    raise ValueError("Could not capture a stable rolling ledger publication. Retry after publication completes.")
