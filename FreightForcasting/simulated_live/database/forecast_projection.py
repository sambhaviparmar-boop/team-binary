"""Read calibrated publications for offline planning with explicit availability and admission."""

from datetime import date, datetime, timedelta
from types import MappingProxyType

from psycopg.rows import dict_row

from ..automation.config import LOCAL_ZONE
from ..csv_provider import HistoricalCSVProvider
from ..forecast_contract import RESEARCH_ONLY
from ..inference import CALIBRATION_SHA, CALIBRATION_VERSION, MODEL_SHA, MODEL_VERSION
from ..provider import SCENARIO_COLUMNS
from .forecast_sync import archive_connection, environment_target


class ForecastProjection:
    """Return a read-only calibrated distribution; raw endpoints are unavailable."""

    def __init__(self, target):
        self.target = target
        registry = HistoricalCSVProvider().scenario_registry()
        self.scenarios = set(registry[list(SCENARIO_COLUMNS)].itertuples(index=False, name=None))

    @classmethod
    def from_environment(cls):
        return cls(environment_target("FREIGHTIQ_FORECAST_PROJECTION_URL"))

    def select(self, *, scenario, origin, horizon_days, planning_as_of, mode="research", require_raw=False):
        if mode != "research":
            raise ValueError("Research forecast publications have no operational admission.")
        if require_raw:
            raise ValueError("Raw quantile endpoints are unavailable in sealed forecast publications.")
        if (not isinstance(scenario, tuple) or len(scenario) != len(SCENARIO_COLUMNS)
                or any(not isinstance(value, str) for value in scenario) or scenario not in self.scenarios):
            raise ValueError("Unsupported forecasting scenario. Use an exact route, vessel and commodity key.")
        if type(horizon_days) is not int or horizon_days not in (30, 60):
            raise ValueError("Only the published 30- and 60-day horizons are available.")
        if type(origin) is not date or not isinstance(planning_as_of, datetime) or planning_as_of.utcoffset() is None:
            raise ValueError("Supply a forecast origin and an offset-aware planning timestamp.")
        if origin != planning_as_of.astimezone(LOCAL_ZONE).date():
            raise ValueError("The requested forecast origin is stale or future for the project-local planning date.")

        with archive_connection(self.target, writer=False) as connection, connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            with connection.cursor(row_factory=dict_row) as cursor:
                rows = cursor.execute("""
                    SELECT * FROM research.sprint3_forecast_projection
                    WHERE forecast_origin = %s AND available_at <= %s
                """, (origin, planning_as_of)).fetchall()
        if not rows:
            raise ValueError("No verified publication was available at the planning timestamp.")

        expected_keys = {(key, horizon) for key in self.scenarios for horizon in (30, 60)}
        actual_keys = {(tuple(row[key] for key in SCENARIO_COLUMNS), row["horizon_days"]) for row in rows}
        identity = ("manifest_sha256", "input_snapshot_checksum", "publication_run_id", "available_at",
                    "model_checksum", "calibration_checksum", "observation_cutoff")
        if (len(rows) != 24 or actual_keys != expected_keys
                or any(len({row[key] for row in rows}) != 1 for key in identity)):
            raise ValueError("The requested publication is incomplete or mixes forecast snapshots.")
        for row in rows:
            q10, q50, q90 = (row[key] for key in ("q10", "q50", "q90"))
            if (row["model_checksum"] != MODEL_SHA or row["model_version"] != MODEL_VERSION
                    or row["calibration_checksum"] != CALIBRATION_SHA or row["calibration_version"] != CALIBRATION_VERSION
                    or row["forecast_status"] != RESEARCH_ONLY or row["raw_endpoints_available"] is not False
                    or row["observation_cutoff"] != origin - timedelta(days=1)
                    or row["target_date"] != origin + timedelta(days=row["horizon_days"])
                    or (row["currency"], row["freight_rate_unit"]) != ("USD", "USD/DMT")
                    or not all(q.is_finite() for q in (q10, q50, q90)) or not 0 < q10 <= q50 <= q90
                    or row["generated_at_utc"] > row["available_at"]):
                raise ValueError("Forecast values, dates or provenance do not authorize this research publication.")
            if tuple(row[key] for key in SCENARIO_COLUMNS) == scenario and row["horizon_days"] == horizon_days:
                selected = row
        return MappingProxyType(selected)
