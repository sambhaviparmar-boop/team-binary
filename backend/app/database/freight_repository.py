"""Read existing verified interfaces. Never write or silently change sources."""

from dataclasses import dataclass
from concurrent.futures import Future
from datetime import datetime, timezone
import hashlib
import json
from threading import Lock

import numpy as np
import pandas as pd
from psycopg.conninfo import make_conninfo

from FreightForcasting.freight_data import (
    _database_url,
    load_freight_observations,
    load_research_observations,
)


class FreightDataError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 503):
        self.code, self.message, self.status_code = code, message, status_code
        super().__init__(message)


@dataclass(frozen=True)
class FreightSnapshot:
    frame: pd.DataFrame
    source: str
    read_at: datetime
    revision: str


def read_only_dsn() -> str:
    # The existing helper loads the repository-root .env without overriding the
    # process environment. The DSN never crosses the HTTP boundary.
    return make_conninfo(
        _database_url(),
        options="-c default_transaction_read_only=on -c statement_timeout=30000 -c search_path=public,pg_catalog",
    )


_flight_lock = Lock()
_live_reads: dict[str, Future] = {}


def load_live_observations(database_url: str) -> pd.DataFrame:
    """Coalesce concurrent full-history reads; never cache a completed snapshot.

    The dashboard loads three endpoints together. Planning the same 261-chunk
    query three times concurrently wastes memory on the existing local server.
    Followers share only the currently pending read and the original validation.
    Once it finishes, the next request performs a new database read.
    """
    with _flight_lock:
        pending = _live_reads.get(database_url)
        leader = pending is None
        if leader:
            pending = Future()
            _live_reads[database_url] = pending
    if leader:
        try:
            pending.set_result(load_freight_observations(require_capesize=True, database_url=database_url))
        except BaseException as error:
            pending.set_exception(error)
        finally:
            with _flight_lock:
                del _live_reads[database_url]
    return pending.result()


class FreightRepository:
    def load(self, source: str = "postgresql") -> FreightSnapshot:
        try:
            if source == "postgresql":
                frame = load_live_observations(read_only_dsn())
            elif source == "research_csv":
                frame = load_research_observations()
            else:
                raise FreightDataError("INVALID_SOURCE", "Choose postgresql or research_csv.", 422)
        except FreightDataError:
            raise
        except ValueError:
            raise FreightDataError(
                "DATA_VALIDATION_FAILED",
                "The selected historical source failed existing validation. No substitute data was served.",
                502,
            ) from None
        except Exception:
            # Never expose DSNs, SQL diagnostics, credentials or raw exceptions.
            raise FreightDataError(
                "DATABASE_UNAVAILABLE" if source == "postgresql" else "CSV_UNAVAILABLE",
                "PostgreSQL is unavailable or unconfigured. Configure an authorized read-only DATABASE_URL, or explicitly select the validated research CSV source."
                if source == "postgresql" else "The validated research CSV source is unavailable. No substitute data was served.",
            ) from None

        required = ["assessment_date", "record_id", "route_id", "origin_port", "destination_port",
                    "vessel_class", "commodity", "freight_rate_usd_per_tonne", "rate_unit", "target_data_type"]
        def _parse_cargo_tonnes(payload):
            if payload is None or (isinstance(payload, float) and not np.isfinite(payload)):
                return None
            if isinstance(payload, str):
                try:
                    data = json.loads(payload)
                except (ValueError, TypeError):
                    return None
            elif isinstance(payload, dict):
                data = payload
            else:
                return None
            if not isinstance(data, dict) or "cargo_quantity_tonnes" not in data:
                return None
            value = data["cargo_quantity_tonnes"]
            if value is None or isinstance(value, bool):
                return None
            try:
                num = float(value)
            except (TypeError, ValueError):
                return None
            return num if np.isfinite(num) and num > 0 else None

        try:
            extras = [key for key in ("bdi_proxy_value", "bpi_proxy_value") if key in frame]
            parcels = frame.raw_payload.map(_parse_cargo_tonnes) if "raw_payload" in frame else None
            frame = frame.loc[:, required + extras].copy(deep=True)
            if frame.empty or frame.isna().any().any():
                raise ValueError("Missing records")
            if parcels is not None:
                frame["cargo_tonnes"] = parcels.astype(float)
            frame["assessment_date"] = pd.to_datetime(frame["assessment_date"], errors="raise")
            rates = frame["freight_rate_usd_per_tonne"].astype(float)
            if not np.isfinite(rates).all() or not rates.gt(0).all():
                raise ValueError("Invalid rates")
            if set(frame.rate_unit) != {"USD/DMT"} or set(frame.target_data_type) != {"synthetic"}:
                raise ValueError("Invalid provenance")
            if frame.record_id.duplicated().any() or frame.duplicated(["assessment_date", "route_id", "vessel_class", "commodity"]).any():
                raise ValueError("Duplicate records")
            frame["freight_rate_usd_per_tonne"] = rates
            frame = frame.sort_values(["assessment_date", "record_id"]).reset_index(drop=True)
            revision = hashlib.sha256(frame.to_csv(index=False, float_format="%.6f", lineterminator="\n").encode()).hexdigest()
        except Exception:
            raise FreightDataError("DATA_VALIDATION_FAILED", "Historical records failed dashboard validation. No partial snapshot was served.", 502) from None
        return FreightSnapshot(frame, source, datetime.now(timezone.utc), revision)
