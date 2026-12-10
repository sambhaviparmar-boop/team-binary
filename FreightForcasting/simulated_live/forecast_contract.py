"""Offline forecast schema and source-use policy."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Protocol

import pandas as pd


class DataSource(StrEnum):
    HISTORICAL = "HISTORICAL_SYNTHETIC_BENCHMARK"
    FROZEN_V2 = "HISTORICAL_PLUS_FROZEN_V2_SYNTHETIC"
    OFFLINE = "UNVERIFIED_OFFLINE_OBSERVATIONS"


HISTORICAL_REPLAY = "HISTORICAL_REPLAY"
RESEARCH_ONLY = "RESEARCH_ONLY_UNAPPROVED_SIMULATION"
HISTORICAL_PROVIDER_VERSION = "historical-csv-v1"
RESEARCH_PROVIDER_VERSION = "research-v2-csv-v1"
STATUS_BY_SOURCE = {
    DataSource.HISTORICAL: HISTORICAL_REPLAY,
    DataSource.FROZEN_V2: RESEARCH_ONLY,
    DataSource.OFFLINE: RESEARCH_ONLY,
}

FORECAST_COLUMNS = (
    "forecast_id", "forecast_origin", "observation_cutoff", "target_date", "horizon_days",
    "scenario_id", "route_id", "origin_port", "destination_port", "vessel_class", "commodity",
    "q10", "q50", "q90", "freight_rate_unit", "data_source_classification", "data_provider_version",
    "input_snapshot_checksum", "model_version", "model_checksum", "calibration_version",
    "calibration_checksum", "raw_quantile_crossing", "forecast_status", "generated_at_utc",
)


@dataclass(frozen=True)
class ObservationSnapshot:
    observations: pd.DataFrame
    data_source_classification: DataSource
    data_provider_version: str


class ObservationProvider(Protocol):
    def read_observations(self, start: date, cutoff: date) -> ObservationSnapshot:
        """Read observations in the inclusive interval, available as of cutoff."""


def validate_offline_output(forecasts):
    if tuple(forecasts.columns) != FORECAST_COLUMNS or forecasts.empty:
        raise ValueError("Expected the complete offline forecast contract.")
    expected = forecasts["data_source_classification"].map(STATUS_BY_SOURCE)
    if expected.isna().any() or not expected.eq(forecasts["forecast_status"]).all():
        raise ValueError("Forecast status does not authorize the declared data source.")
    for version, source in ((HISTORICAL_PROVIDER_VERSION, DataSource.HISTORICAL), (RESEARCH_PROVIDER_VERSION, DataSource.FROZEN_V2)):
        rows = forecasts.loc[forecasts["data_provider_version"].eq(version), "data_source_classification"]
        if not rows.eq(source).all():
            raise ValueError("The forecast data source disagrees with its registered CSV provider.")


def require_operational_approval(forecasts):
    """Fail closed at a future optimizer's operational admission boundary."""
    validate_offline_output(forecasts)
    raise ValueError("Phase 4A forecasts are offline and have no operational approval.")
