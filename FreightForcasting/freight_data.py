"""Load the calibrated and optional Capesize freight sources for Sprint 2."""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg


CANONICAL_SOURCE = "FreightIQ_Freight_Forecasting_2021_2025_Calibrated.csv"
INPUT_COLUMNS = (
    "assessment_date", "record_id", "source_id", "lane_id", "route_id",
    "origin_port", "destination_port", "commodity", "vessel_class",
    "freight_rate_usd_per_tonne", "rate_unit", "route_distance_nm",
    "bdi_proxy_value", "bpi_proxy_value", "target_data_type",
    "index_data_type", "extreme_flag", "source_reference",
    "assumptions_notes", "raw_payload", "imported_at",
)
SERIES_COLUMNS = ["route_id", "vessel_class", "commodity"]
NUMERIC_COLUMNS = [
    "freight_rate_usd_per_tonne", "route_distance_nm", "bdi_proxy_value", "bpi_proxy_value",
]
EXPECTED_DATES = pd.date_range("2021-01-01", "2025-12-31", freq="D")
SCRIPTS = Path(__file__).resolve().parents[1] / "Data Collection" / "08_Code_and_Handover" / "scripts"
CAPE_CONFIG = SCRIPTS / "capesize" / "capesize_config.json"
CAPE_SOURCE = json.loads(CAPE_CONFIG.read_text(encoding="utf-8"))["dataset_name"] + ".csv"


FREIGHT_QUERY = """
    SELECT f.assessment_date, f.record_id, f.source_id, f.lane_id, f.route_id,
           f.origin_port, f.destination_port, f.commodity, f.vessel_class,
           f.freight_rate_usd_per_tonne, f.rate_unit, f.route_distance_nm,
           f.bdi_proxy_value, f.bpi_proxy_value, f.target_data_type,
           f.index_data_type, f.extreme_flag, f.source_reference,
           f.assumptions_notes, f.raw_payload ->> 'raw_payload' AS raw_payload,
           f.imported_at, s.source_name
    FROM freight_observations AS f
    JOIN data_sources AS s ON s.source_id = f.source_id
    WHERE s.source_name = ANY(%s) AND s.dataset_type = %s
    ORDER BY f.assessment_date, f.record_id
"""


def _database_url():
    config_path = (
        Path(__file__).resolve().parents[1] / "Data Collection"
        / "08_Code_and_Handover" / "scripts" / "db_config.py"
    )
    spec = importlib.util.spec_from_file_location("freightiq_db_config", config_path)
    config = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config)
    return config.get_database_url()


def expected_scenarios(source):
    if source == CANONICAL_SOURCE:
        return set(pd.read_csv(SCRIPTS / CANONICAL_SOURCE, usecols=SERIES_COLUMNS)
                   [SERIES_COLUMNS].drop_duplicates().itertuples(index=False, name=None))
    config = json.loads(CAPE_CONFIG.read_text(encoding="utf-8"))
    return {(s["route_id"], config["vessel_class"], s["commodity"]) for s in config["scenarios"]}


def _prepare_frame(rows, require_capesize=False):
    frame = pd.DataFrame.from_records(rows, columns=[*INPUT_COLUMNS, "source_name"])
    if frame.empty:
        raise ValueError("The calibrated freight source returned no observations.")
    if frame.isna().any().any():
        raise ValueError("Freight observations contain missing input values.")
    if any(frame[column].astype(str).str.strip().eq("").any() for column in INPUT_COLUMNS):
        raise ValueError("Freight observations contain blank input values.")
    if frame["record_id"].duplicated().any():
        raise ValueError("Freight observations contain duplicate record IDs.")
    if frame.duplicated([*SERIES_COLUMNS, "assessment_date"]).any():
        raise ValueError("Freight observations repeat a date within a series.")

    sources = set(frame["source_name"])
    required = {CANONICAL_SOURCE, CAPE_SOURCE} if require_capesize else {CANONICAL_SOURCE}
    if not required <= sources <= {CANONICAL_SOURCE, CAPE_SOURCE}:
        raise ValueError("Required freight sources are missing.")
    for source, group in frame.groupby("source_name", sort=False):
        actual = set(group[SERIES_COLUMNS].drop_duplicates().itertuples(index=False, name=None))
        if actual != expected_scenarios(source):
            raise ValueError(f"Unexpected scenarios for {source}.")
    dates = pd.to_datetime(frame["assessment_date"], errors="raise")
    series = frame.assign(assessment_date=dates).groupby(SERIES_COLUMNS, sort=False)
    if any(
        not pd.DatetimeIndex(group["assessment_date"]).sort_values().equals(EXPECTED_DATES)
        for _, group in series
    ):
        raise ValueError("Freight history must contain complete daily series for 2021 through 2025.")
    if not pd.MultiIndex.from_arrays([dates, frame["record_id"]]).is_monotonic_increasing:
        raise ValueError("Freight observations are not in chronological key order.")

    frame[NUMERIC_COLUMNS] = frame[NUMERIC_COLUMNS].astype("float64")
    if not np.isfinite(frame[NUMERIC_COLUMNS]).all().all() or (frame[NUMERIC_COLUMNS] <= 0).any().any():
        raise ValueError("Freight rates, distances and proxies must be finite and positive.")
    if (
        set(frame["target_data_type"]) != {"synthetic"}
        or set(frame["index_data_type"]) != {"synthetic_proxy_not_historical_observation"}
        or set(frame["rate_unit"]) != {"USD/DMT"}
    ):
        raise ValueError("Unexpected classification or rate unit in the calibrated freight data.")
    if not pd.api.types.is_bool_dtype(frame["extreme_flag"]):
        raise ValueError("Calibrated freight extreme flags must be PostgreSQL Booleans.")
    proxy_counts = frame.groupby("assessment_date")[["bdi_proxy_value", "bpi_proxy_value"]].nunique()
    if proxy_counts.ne(1).any().any():
        raise ValueError("Freight sources disagree on daily BDI/BPI proxy values.")
    config = json.loads(CAPE_CONFIG.read_text(encoding="utf-8"))
    cape_scenarios = {(s["route_id"], s["commodity"]): s for s in config["scenarios"]}
    for row in frame.itertuples(index=False):
        try:
            payload = json.loads(row.raw_payload)
            if row.source_name == CANONICAL_SOURCE:
                reviewed_rate = float(payload["freight_rate_usd_per_tonne"])
                if not np.isfinite(reviewed_rate) or reviewed_rate <= 0:
                    raise ValueError("Invalid reviewed rate.")
            else:
                scenario = cape_scenarios[(row.route_id, row.commodity)]
                if (payload["generation_method"] != config["generation_method"]
                        or payload["trade_lane_route_id"] != scenario["trade_lane_route_id"]
                        or payload["cargo_quantity_tonnes"] != config["scenario_cargo_quantity_tonnes"]
                        or row.route_distance_nm != scenario["route_distance_nm"]
                        or row.source_reference != config["source_reference"]
                        or "freight_rate_usd_per_tonne" in payload):
                    raise ValueError("Invalid synthetic Capesize provenance.")
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError(f"Invalid {row.source_name} payload in {row.record_id}.") from error

    frame["assessment_date"] = dates.dt.strftime("%Y-%m-%d").astype(object)
    frame["extreme_flag"] = frame["extreme_flag"].map({True: "t", False: "f"}).astype(object)
    frame["imported_at"] = pd.to_datetime(frame["imported_at"], utc=True, errors="raise").astype(str).astype(object)
    return frame.loc[:, list(INPUT_COLUMNS)]


def load_freight_observations(*, require_capesize=False, database_url=None):
    """Load the 21-column snapshot using a read-only transaction."""
    url = database_url or _database_url()
    try:
        with psycopg.connect(url, connect_timeout=5) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
                cursor.execute(FREIGHT_QUERY, ([CANONICAL_SOURCE, CAPE_SOURCE], "synthetic"))
                rows = cursor.fetchall()
    except (psycopg.Error, ValueError):
        raise RuntimeError(
            "Could not read calibrated freight observations. Check DATABASE_URL, "
            "database availability, and read permissions."
        ) from None
    return _prepare_frame(rows, require_capesize)


def load_research_observations():
    """Load the checksummed CSVs. Capesize database metadata is intentionally blank."""
    capesize_dir = str(CAPE_CONFIG.parent)
    if capesize_dir not in sys.path:
        sys.path.append(capesize_dir)
    from validate_capesize_data import validate

    original, cape = validate()
    combined = pd.concat([original, cape], ignore_index=True)
    combined[NUMERIC_COLUMNS] = combined[NUMERIC_COLUMNS].astype(float)
    return combined.sort_values(
        ["assessment_date", "record_id"], ignore_index=True
    )
