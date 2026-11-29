"""Read the canonical historical freight series into the Sprint 2 input shape."""

import importlib.util
import json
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
EXPECTED_SERIES_COUNT = 8

FREIGHT_QUERY = """
    SELECT f.assessment_date, f.record_id, f.source_id, f.lane_id, f.route_id,
           f.origin_port, f.destination_port, f.commodity, f.vessel_class,
           f.freight_rate_usd_per_tonne, f.rate_unit, f.route_distance_nm,
           f.bdi_proxy_value, f.bpi_proxy_value, f.target_data_type,
           f.index_data_type, f.extreme_flag, f.source_reference,
           f.assumptions_notes, f.raw_payload ->> 'raw_payload' AS raw_payload,
           f.imported_at
    FROM freight_observations AS f
    JOIN data_sources AS s ON s.source_id = f.source_id
    WHERE s.source_name = %s AND s.dataset_type = %s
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


def _prepare_frame(rows):
    frame = pd.DataFrame.from_records(rows, columns=INPUT_COLUMNS)
    if frame.empty:
        raise ValueError("The calibrated freight source returned no observations.")
    if frame.isna().any().any():
        raise ValueError("Calibrated freight observations contain missing input values.")
    if any(frame[column].astype(str).str.strip().eq("").any() for column in INPUT_COLUMNS):
        raise ValueError("Calibrated freight observations contain blank input values.")
    if frame.duplicated(["assessment_date", "record_id"]).any():
        raise ValueError("Calibrated freight observations contain duplicate composite keys.")
    if frame.duplicated([*SERIES_COLUMNS, "assessment_date"]).any():
        raise ValueError("Calibrated freight observations repeat a date within a series.")

    dates = pd.to_datetime(frame["assessment_date"], errors="raise")
    series = frame.assign(assessment_date=dates).groupby(SERIES_COLUMNS, sort=False)
    if series.ngroups != EXPECTED_SERIES_COUNT or any(
        not pd.DatetimeIndex(group["assessment_date"]).sort_values().equals(EXPECTED_DATES)
        for _, group in series
    ):
        raise ValueError("Calibrated freight history must contain eight complete daily series for 2021–2025.")
    if not pd.MultiIndex.from_arrays([dates, frame["record_id"]]).is_monotonic_increasing:
        raise ValueError("Calibrated freight observations are not in chronological key order.")

    frame[NUMERIC_COLUMNS] = frame[NUMERIC_COLUMNS].astype("float64")
    if not np.isfinite(frame[NUMERIC_COLUMNS]).all().all() or (frame[NUMERIC_COLUMNS] <= 0).any().any():
        raise ValueError("Calibrated rates, distances and proxies must be finite and positive.")
    if (
        set(frame["target_data_type"]) != {"synthetic"}
        or set(frame["index_data_type"]) != {"synthetic_proxy_not_historical_observation"}
        or set(frame["rate_unit"]) != {"USD/DMT"}
    ):
        raise ValueError("Unexpected classification or rate unit in the calibrated freight data.")
    if not pd.api.types.is_bool_dtype(frame["extreme_flag"]):
        raise ValueError("Calibrated freight extreme flags must be PostgreSQL Booleans.")
    for payload in frame["raw_payload"]:
        try:
            reviewed_rate = float(json.loads(payload)["freight_rate_usd_per_tonne"])
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError("Invalid reviewed rate in the embedded freight payload.") from error
        if not np.isfinite(reviewed_rate) or reviewed_rate <= 0:
            raise ValueError("Invalid reviewed rate in the embedded freight payload.")

    frame["assessment_date"] = dates.dt.strftime("%Y-%m-%d").astype(object)
    frame["extreme_flag"] = frame["extreme_flag"].map({True: "t", False: "f"}).astype(object)
    frame["imported_at"] = pd.to_datetime(frame["imported_at"], utc=True, errors="raise").astype(str).astype(object)
    return frame


def load_freight_observations():
    """Load the 21-column calibrated snapshot using a read-only transaction."""
    url = _database_url()
    try:
        with psycopg.connect(url, connect_timeout=5) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
                cursor.execute(FREIGHT_QUERY, (CANONICAL_SOURCE, "synthetic"))
                rows = cursor.fetchall()
    except (psycopg.Error, ValueError):
        raise RuntimeError(
            "Could not read calibrated freight observations. Check DATABASE_URL, "
            "database availability, and read permissions."
        ) from None
    return _prepare_frame(rows)
