"""Publish validated V2 observation revisions and expose bounded Phase 4A snapshots."""

from datetime import date
import re
from shutil import copyfile
from uuid import uuid4

import pandas as pd

from FreightForcasting.simulated_live.csv_provider import read_verified_csv
from FreightForcasting.simulated_live.forecast_contract import DataSource, ObservationSnapshot
from FreightForcasting.simulated_live.generate_extension import (
    CHECKPOINT_NAME, CSV_NAME, MANIFEST_NAME, atomic_publish, committed_prefix,
    generate_extension, json_bytes, read_commitments, read_observations,
)
from FreightForcasting.simulated_live.provider import DAY, completed_day, file_sha, read_json
from FreightForcasting.simulated_live.synthetic_provider import SyntheticProvider
from FreightForcasting.simulated_live.validate_extension import validate_observations
from .config import FROZEN, FROZEN_END, FROZEN_HASHES, LOCAL_ZONE, PROVIDER_VERSION, SPEC_HASHES, V2_BOUNDARY, V2_CONFIG
from .storage import publication_staging


def build_generator():
    for path, digest in {**SPEC_HASHES, **{FROZEN / name: sha for name, sha in FROZEN_HASHES.items()}}.items():
        if file_sha(path) != digest:
            raise ValueError(f"Pinned V2 file checksum mismatch: {path.name}.")
    return SyntheticProvider.from_repository(V2_CONFIG, V2_BOUNDARY)


class ObservationLedger:
    def __init__(self, workspace):
        self.revisions = workspace / "observations"
        self.pointer = workspace / "state" / "current_observations.json"

    def current(self):
        if not self.pointer.exists():
            return None
        state = read_json(self.pointer)
        if (not isinstance(state, dict) or not re.fullmatch(r"[a-f0-9]{32}", state.get("revision", ""))
                or set(state.get("hashes", {})) != set(FROZEN_HASHES)):
            raise ValueError("Invalid observation publication pointer.")
        date.fromisoformat(state["through"])
        return state

    def directory(self, state):
        path = self.revisions / state["revision"]
        if path.resolve() != path:
            raise ValueError("Observation revision points outside its publication path.")
        return path

    def missing_or_invalid(self, state):
        path = self.directory(state)
        damaged = []
        for name, expected in state["hashes"].items():
            file = path / name
            if not file.is_file():
                damaged.append(name)
            elif file_sha(file) != expected:
                if name != CHECKPOINT_NAME:
                    raise ValueError(f"Published observation integrity mismatch: {name}.")
                damaged.append(name)
        return damaged

    def _commit(self, stage, provider, cutoff, now, previous=None, expected=None):
        manifest = read_json(stage / MANIFEST_NAME)
        hashes = {name: file_sha(stage / name) for name in FROZEN_HASHES}
        if (manifest["last_observation_date"] != cutoff.isoformat()
                or hashes[CSV_NAME] != manifest["csv_sha256"]
                or hashes[CHECKPOINT_NAME] != manifest["checkpoint_sha256"]):
            raise ValueError("Staged observations do not match the generation manifest.")
        if expected is not None and hashes != expected:
            raise ValueError("Observation recovery did not reproduce the committed revision.")
        rows = read_observations(stage / CSV_NAME)
        validate_observations(rows, provider, cutoff)
        if (manifest["freight_rows"] != len(rows)
                or (previous is not None and expected is None and len(rows) != previous["rows"] + 12)):
            raise ValueError("Staged observation count differs from the expected publication count.")
        committed_prefix(rows, FROZEN_END, read_json(FROZEN / MANIFEST_NAME))
        for through, _ in read_commitments(stage, provider, completed_day(LOCAL_ZONE.key, now)):
            if through != cutoff:
                raise ValueError("Staged V2 checkpoint and manifest cutoff disagree.")
        if previous is not None:
            old = self.directory(previous) / CSV_NAME
            if old.is_file() and not (stage / CSV_NAME).read_bytes().startswith(old.read_bytes()):
                raise ValueError("New observations changed the published prefix.")
        revision = uuid4().hex
        stage.rename(self.revisions / revision)
        state = {"revision": revision, "through": cutoff.isoformat(), "hashes": hashes, "rows": len(rows)}
        atomic_publish(self.pointer, json_bytes(state))
        if previous is not None:
            # Superseded working copies contain only these files. The frozen release is separate.
            old = self.directory(previous)
            old_files = list(old.iterdir()) if old.is_dir() else []
            if old_files and all(path.is_file() and path.name in (*FROZEN_HASHES, ".generator.lock") for path in old_files):
                for path in old_files:
                    path.unlink()
                old.rmdir()
        return state

    def _stage(self, source, provider, cutoff, now, *, previous=None, recover=False):
        self.revisions.mkdir(parents=True, exist_ok=True)
        with publication_staging(self.revisions) as scratch:
            stage = scratch / "snapshot"
            stage.mkdir()
            for name in FROZEN_HASHES:
                copyfile(source / name, stage / name)
            if cutoff != FROZEN_END or recover:
                generate_extension(provider, stage, cutoff, now=now)
            expected = previous["hashes"] if recover else FROZEN_HASHES if previous is None else None
            return self._commit(stage, provider, cutoff, now, previous=previous, expected=expected)

    def ensure_current(self, provider, cutoff, now):
        state = self.current()
        if state is None:
            return self._stage(FROZEN, provider, FROZEN_END, now), "initialized"
        through = date.fromisoformat(state["through"])
        if not FROZEN_END <= through <= cutoff:
            raise ValueError("The requested run cannot precede the committed observation cutoff.")
        if self.missing_or_invalid(state):
            # Rebuild from pinned V2, then compare every file with the original commitment.
            return self._stage(FROZEN, provider, through, now, previous=state, recover=True), "recovered"
        return state, "verified"

    def append_day(self, previous, provider, day, now):
        if day != date.fromisoformat(previous["through"]) + DAY:
            raise ValueError("Observation publication must advance exactly one day.")
        return self._stage(self.directory(previous), provider, day, now, previous=previous)


class RollingV2Provider:
    def __init__(self, historical, ledger, state):
        self._historical = historical
        self._extension = read_verified_csv(ledger.directory(state) / CSV_NAME, state["hashes"][CSV_NAME])

    def read_observations(self, start, cutoff):
        history = self._historical.read_observations(start, cutoff).observations
        dates = self._extension["assessment_date"]
        rolling = self._extension.loc[dates.between(pd.Timestamp(start), pd.Timestamp(cutoff))]
        return ObservationSnapshot(pd.concat([history, rolling], ignore_index=True), DataSource.OFFLINE, PROVIDER_VERSION)
