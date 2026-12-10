"""Checksum-verified CSV providers for the benchmark and V2 research replay."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pandas as pd

from FreightForcasting.freight_data import CANONICAL_SOURCE, CAPE_SOURCE, SCRIPTS

from .forecast_contract import HISTORICAL_PROVIDER_VERSION, RESEARCH_PROVIDER_VERSION, DataSource, ObservationSnapshot
from .provider import HERE


FROZEN_V2_PATH = HERE.parent / "data" / "simulated_live" / "2026-12-05-v2" / "synthetic_freight_extension.csv"
HISTORICAL_SHA = "caf50a54b6dcdd7c7a032fb9b86c3c0385dcdc97dd81d5e7b41354e4d9b2ed9c"
CAPESIZE_SHA = "4ead6fba520f7e96129e8c36c022d1cfac2a6e5b7c786b3996404ccea18043d0"
FROZEN_V2_SHA = "5f81993fa4fe0c6e04e0a612e165f55f2a129efcefee8d3ba7a0cd527475536c"


def read_verified_csv(path, expected):
    content = Path(path).read_bytes()
    if sha256(content).hexdigest() != expected:
        raise ValueError(f"Observation CSV checksum mismatch: {Path(path).name}.")
    frame = pd.read_csv(BytesIO(content), dtype=str, keep_default_na=False)
    frame["assessment_date"] = pd.to_datetime(frame["assessment_date"], format="%Y-%m-%d")
    return frame


class HistoricalCSVProvider:
    def __init__(self, directory=SCRIPTS):
        directory = Path(directory)
        capesize_path = directory / "capesize" / CAPE_SOURCE
        if not capesize_path.is_file():
            capesize_path = directory / CAPE_SOURCE
        self._historical = pd.concat([
            read_verified_csv(directory / CANONICAL_SOURCE, HISTORICAL_SHA),
            read_verified_csv(capesize_path, CAPESIZE_SHA),
        ], ignore_index=True)

    def read_observations(self, start, cutoff):
        dates = self._historical["assessment_date"]
        frame = self._historical.loc[dates.between(pd.Timestamp(start), pd.Timestamp(cutoff))].copy()
        return ObservationSnapshot(frame, DataSource.HISTORICAL, HISTORICAL_PROVIDER_VERSION)

    def scenario_registry(self):
        return self._historical[["route_id", "vessel_class", "commodity", "origin_port", "destination_port", "rate_unit"]].drop_duplicates()


class ResearchCSVProvider:
    def __init__(self, historical, extension_path=FROZEN_V2_PATH):
        self._historical = historical
        self._extension = read_verified_csv(extension_path, FROZEN_V2_SHA)

    def read_observations(self, start, cutoff):
        history = self._historical.read_observations(start, cutoff).observations
        dates = self._extension["assessment_date"]
        extension = self._extension.loc[dates.between(pd.Timestamp(start), pd.Timestamp(cutoff))]
        frame = pd.concat([history, extension], ignore_index=True)
        return ObservationSnapshot(frame, DataSource.FROZEN_V2, RESEARCH_PROVIDER_VERSION)
