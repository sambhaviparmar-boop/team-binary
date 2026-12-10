"""Daily observation contract shared by providers and replay tools."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
from typing import Protocol
from zoneinfo import ZoneInfo


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONFIG_PATH = HERE / "simulation_config.json"
BOUNDARY_PATH = HERE / "boundary_manifest.json"
DEFAULT_OUTPUT = HERE.parent / "data" / "simulated_live" / "ledger"
DAY = timedelta(days=1)
SCENARIO_COLUMNS = ("route_id", "vessel_class", "commodity")
RATE = "freight_rate_usd_per_tonne"
PROXIES = ("bdi_proxy_value", "bpi_proxy_value")
TARGET_TYPE = "synthetic"
INDEX_TYPE = "synthetic_proxy_not_historical_observation"
UNIT = "USD/DMT"
UNRESOLVED = ("source_id", "lane_id", "imported_at")
CSV_COLUMNS = (
    "assessment_date", "record_id", "source_id", "lane_id", "route_id",
    "origin_port", "destination_port", "commodity", "vessel_class", RATE,
    "rate_unit", "route_distance_nm", *PROXIES, "target_data_type", "index_data_type",
    "extreme_flag", "source_reference", "assumptions_notes", "raw_payload", "imported_at",
)


@dataclass(frozen=True)
class DailyBatch:
    """Values for one market date, with lineage in each observation payload."""

    assessment_date: date
    observations: tuple[dict[str, str], ...]


class DailyProvider(Protocol):
    def next_day(self, assessment_date: date) -> DailyBatch:
        """Return the next complete assessment date in this provider's stream."""


def completed_day(timezone: str, now: datetime | None = None) -> date:
    zone = ZoneInfo(timezone)
    if now is not None and (now.tzinfo is None or now.utcoffset() is None):
        raise ValueError("The cutoff clock requires a timezone-aware timestamp.")
    local = datetime.now(zone) if now is None else now.astimezone(zone)
    return local.date() - DAY


def days_between(start: date, end: date):
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def file_sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def object_sha(value) -> str:
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def scenario_id(key) -> str:
    return "/".join(key)


def record_id(version: str, key, assessment_date: date) -> str:
    return f"FIQ-SIM-{version.removeprefix('freightiq-sim-').upper()}-{'-'.join(key)}-{assessment_date:%Y%m%d}"
