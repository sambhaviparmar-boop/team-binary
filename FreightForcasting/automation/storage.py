"""File publication, recovery and execution records for a research workspace."""

from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory
from uuid import uuid4

import numpy as np
import pandas as pd

from FreightForcasting.simulated_live.forecast_contract import FORECAST_COLUMNS, RESEARCH_ONLY, validate_offline_output
from FreightForcasting.simulated_live.generate_extension import atomic_publish, json_bytes
from FreightForcasting.simulated_live.provider import DAY, file_sha, object_sha, read_json
from .config import GENERATOR_VERSION, PROVIDER_VERSION, scheduled_time


EXTRA_COLUMNS = ("generator_version", "scheduled_at", "execution_kind", "simulated_execution", "publication_run_id")
ROLLING_COLUMNS = (*FORECAST_COLUMNS, *EXTRA_COLUMNS)
FORECAST_FILES = ("forecasts.csv", "forecasts.json")


@contextmanager
def publication_staging(parent):
    if os.name != "nt":
        with TemporaryDirectory(prefix=".stage-", dir=parent) as scratch:
            yield Path(scratch)
        return

    # Python 3.13 gives TemporaryDirectory a private Windows ACL that survives rename.
    scratch = parent / f".stage-{uuid4().hex}"
    scratch.mkdir()
    try:
        yield scratch
    finally:
        rmtree(scratch)


def initialize_workspace(workspace, simulated):
    marker = workspace / "state" / "workspace.json"
    expected = {"generator_version": GENERATOR_VERSION, "simulated": simulated}
    if marker.exists():
        if read_json(marker) != expected:
            raise ValueError("Workspace mode or generator version differs from the existing research ledger.")
    else:
        if set(path.name for path in workspace.iterdir()) - {"state"} or set(
                path.name for path in marker.parent.iterdir()) - {".generator.lock"}:
            raise ValueError("Use an empty directory for a new research workspace.")
        atomic_publish(marker, json_bytes(expected))


def run_records(workspace):
    records = [read_json(path) for path in (workspace / "logs").glob("*.json")]
    return sorted(records, key=lambda row: row["started_at_utc"])


def save_run(workspace, run):
    folder = workspace / "logs"
    folder.mkdir(exist_ok=True)
    atomic_publish(folder / f"{run['run_id']}.json", json_bytes(run))


def render_forecasts(frame, origin):
    validate_offline_output(frame.loc[:, list(FORECAST_COLUMNS)])
    origin_text = origin.isoformat()
    expected_dates = {h: (origin + h * DAY).isoformat() for h in (30, 60)}
    q = frame[["q10", "q50", "q90"]].to_numpy(dtype=float)
    if (tuple(frame.columns) != ROLLING_COLUMNS or len(frame) != 24
            or not frame["forecast_status"].eq(RESEARCH_ONLY).all()
            or not frame["data_provider_version"].eq(PROVIDER_VERSION).all()
            or not frame["generator_version"].eq(GENERATOR_VERSION).all()
            or not frame["forecast_origin"].eq(origin_text).all()
            or not frame["observation_cutoff"].eq((origin - DAY).isoformat()).all()
            or not frame["horizon_days"].map(expected_dates).eq(frame["target_date"]).all()
            or frame["scenario_id"].nunique() != 12 or frame["forecast_id"].nunique() != 24
            or not frame.groupby("scenario_id")["horizon_days"].nunique().eq(2).all()
            or frame["input_snapshot_checksum"].nunique() != 1
            or not np.isfinite(q).all() or (q <= 0).any() or (np.diff(q, axis=1) < 0).any()):
        raise ValueError("Invalid or incomplete rolling V2 research forecast batch.")
    return {
        "forecasts.csv": frame.to_csv(index=False, lineterminator="\n").encode("utf-8"),
        "forecasts.json": json_bytes(frame.to_dict(orient="records")),
    }


class ForecastStorage:
    def __init__(self, workspace):
        self.batches = workspace / "forecasts"
        self.manifests = workspace / "manifests" / "forecasts"

    def _paths(self, origin):
        folder = self.batches / origin.isoformat()
        manifest = self.manifests / f"{origin.isoformat()}.json"
        if folder.resolve() != folder or manifest.resolve() != manifest:
            raise ValueError("Forecast path must stay inside the research workspace.")
        return folder, manifest

    def _verified_publication(self, manifest_path, origin):
        seal = read_json(manifest_path)
        record = seal["publication"]
        if record["origin"] != origin.isoformat() or seal["publication_sha256"] != object_sha(record):
            raise ValueError(f"Invalid forecast publication manifest for {origin}.")
        frame = pd.DataFrame.from_records(record["records"], columns=ROLLING_COLUMNS)
        outputs = render_forecasts(frame, origin)
        if {name: sha256(data).hexdigest() for name, data in outputs.items()} != record["files"]:
            raise ValueError(f"Forecast recovery cannot reproduce committed bytes for {origin}.")
        return seal, outputs

    def _existing(self, origin):
        folder, manifest = self._paths(origin)
        local = folder / "publication.json"
        if manifest.exists() and not manifest.is_file():
            raise ValueError(f"Forecast publication path is not a file for {origin}.")
        source = manifest if manifest.is_file() else local
        if not source.is_file():
            if folder.exists():
                raise ValueError(f"Forecast directory has no recoverable publication record for {origin}.")
            return None
        seal, outputs = self._verified_publication(source, origin)
        if local.exists() and local.read_bytes() != json_bytes(seal):
            raise ValueError(f"Forecast publication records disagree for {origin}.")
        for name, data in outputs.items():
            target = folder / name
            if target.exists() and file_sha(target) != sha256(data).hexdigest():
                raise ValueError(f"Published forecast integrity mismatch for {origin}: {name}.")
        return seal, outputs

    def complete(self, origin):
        existing = self._existing(origin)
        folder, manifest = self._paths(origin)
        return existing is not None and manifest.is_file() and all((folder / name).is_file() for name in FORECAST_FILES)

    def reconcile(self, origin):
        existing = self._existing(origin)
        if existing is None:
            return None
        seal, outputs = existing
        folder, manifest = self._paths(origin)
        # The hashed record contains the originally published rows and execution metadata.
        # Repair from those bytes without rerunning inference or assigning a new timestamp.
        recovered = False
        for path, data in [*((folder / name, data) for name, data in outputs.items()),
                           (folder / "publication.json", json_bytes(seal)), (manifest, json_bytes(seal))]:
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                atomic_publish(path, data)
                recovered = True
        return "recovered" if recovered else "verified"

    def publish(self, origin, forecasts, run_id, execution_kind, simulated):
        folder, manifest = self._paths(origin)
        if folder.exists() or manifest.exists():
            raise ValueError(f"Refusing to replace an existing forecast publication for {origin}.")
        frame = forecasts.assign(generator_version=GENERATOR_VERSION,
                                  scheduled_at=scheduled_time(origin).isoformat(), execution_kind=execution_kind,
                                  simulated_execution=simulated, publication_run_id=run_id)
        outputs = render_forecasts(frame, origin)
        record = {"origin": origin.isoformat(), "records": frame.to_dict(orient="records"),
                  "files": {name: sha256(data).hexdigest() for name, data in outputs.items()}}
        seal = json_bytes({"publication": record, "publication_sha256": object_sha(record)})
        self.batches.mkdir(exist_ok=True)
        self.manifests.mkdir(parents=True, exist_ok=True)
        with publication_staging(self.batches) as scratch:
            stage = scratch / "batch"
            stage.mkdir()
            for name, data in outputs.items():
                atomic_publish(stage / name, data)
            atomic_publish(stage / "publication.json", seal)
            stage.rename(folder)
            atomic_publish(manifest, seal)
