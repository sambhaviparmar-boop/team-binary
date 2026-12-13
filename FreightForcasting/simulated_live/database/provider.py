"""Read verified 30-day observation windows from an isolated PostgreSQL mirror."""

from datetime import date, timedelta
import os

import pandas as pd
import psycopg
from psycopg.rows import dict_row

from FreightForcasting.freight_data import CANONICAL_SOURCE, CAPE_SOURCE, expected_scenarios

from ..automation.config import GENERATOR_VERSION
from ..automation.observations import build_generator
from ..csv_provider import HistoricalCSVProvider
from ..forecast_contract import DataSource, ObservationSnapshot
from ..inference import LOOKBACK_DAYS, MODEL_OBSERVATIONS, calendar_date, validate_window
from ..provider import INDEX_TYPE, SCENARIO_COLUMNS, TARGET_TYPE, record_id
from .connection import TEST_DATABASE, ResearchTarget, ResearchTargetError


HISTORICAL_END = date(2025, 12, 31)
RESEARCH_START = date(2026, 1, 1)
PROVIDER_VERSION = "isolated-db-observations-v1"
CONTRACT_COLUMNS = (*MODEL_OBSERVATIONS, "record_id", "origin_port", "destination_port", "rate_unit")
HISTORICAL_SQL = """
    SELECT f.assessment_date, f.record_id, f.route_id, f.vessel_class, f.commodity,
           f.origin_port, f.destination_port, f.rate_unit, f.freight_rate_usd_per_tonne,
           f.bdi_proxy_value, f.bpi_proxy_value, f.target_data_type, f.index_data_type,
           s.source_name, s.dataset_type
    FROM public.freight_observations AS f
    JOIN public.data_sources AS s USING (source_id)
    WHERE f.assessment_date BETWEEN %s AND %s AND s.source_name = ANY(%s)
"""
RESEARCH_SQL = """
    SELECT assessment_date, record_id, route_id, vessel_class, commodity, origin_port,
           destination_port, rate_unit, freight_rate_usd_per_tonne, bdi_proxy_value, bpi_proxy_value,
           target_data_type, index_data_type, scenario_id, generator_version,
           configuration_sha256, historical_boundary_sha256, generation_lineage
    FROM research.synthetic_freight_observations WHERE assessment_date BETWEEN %s AND %s
"""


class ObservationDatabaseError(ValueError):
    """The isolated mirror could not supply a verified observation window."""


class DatabaseObservationProvider:
    def __init__(self, target: ResearchTarget):
        self._target = target
        self._registry = HistoricalCSVProvider().scenario_registry()
        self._historical_keys = {name: expected_scenarios(name) for name in (CANONICAL_SOURCE, CAPE_SOURCE)}
        generator = build_generator()
        self._v2_provenance = {key: generator.provenance[key] for key in (
            "generator_version", "configuration_sha256", "historical_boundary_sha256", "generation_lineage",
        )}

    @classmethod
    def from_environment(cls):
        return cls(ResearchTarget(*(os.environ.get(name, "") for name in (
            "FREIGHTIQ_RESEARCH_PROVIDER_URL", "FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID", "FREIGHTIQ_CANONICAL_SYSTEM_ID",
        ))))

    def _verify_role(self, connection, tables):
        result = connection.execute("""
            SELECT current_database(), control.system_identifier::text,
                   NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls),
                   NOT pg_has_role(r.oid, d.datdba, 'MEMBER'),
                   NOT (has_schema_privilege('research', 'CREATE') OR has_schema_privilege('public', 'CREATE'))
            FROM pg_control_system() AS control
            JOIN pg_database AS d ON d.datname = current_database()
            JOIN pg_roles AS r ON r.rolname = current_user
        """).fetchone()
        if result != (TEST_DATABASE, self._target.system_id, True, True, True):
            raise ObservationDatabaseError("Use the approved isolated database and a dedicated read-only provider role.")
        access = connection.execute("""
            SELECT bool_and(has_table_privilege(relation, 'SELECT') AND
                            NOT (has_table_privilege(relation, 'INSERT') OR has_table_privilege(relation, 'UPDATE') OR
                                 has_table_privilege(relation, 'DELETE') OR has_table_privilege(relation, 'TRUNCATE')))
            FROM unnest(%s::text[]) AS t(relation)
        """, (tables,)).fetchone()[0]
        if not access:
            raise ObservationDatabaseError("The provider role requires read-only access to the selected observation tables.")

    def _read_windows(self, connection, start, cutoff):
        history, research = [], []
        with connection.cursor(row_factory=dict_row) as cursor:
            if start <= HISTORICAL_END:
                history = cursor.execute(HISTORICAL_SQL, (start, min(cutoff, HISTORICAL_END),
                                                        list(self._historical_keys))).fetchall()
            if cutoff >= RESEARCH_START:
                research = cursor.execute(RESEARCH_SQL, (max(start, RESEARCH_START), cutoff)).fetchall()
        return history, research

    def _validate_provenance(self, history, research):
        for row in history:
            key = tuple(row[k] for k in SCENARIO_COLUMNS)
            if row["dataset_type"] != TARGET_TYPE or key not in self._historical_keys[row["source_name"]]:
                raise ObservationDatabaseError("Historical observation source or scenario provenance is invalid.")
        for row in research:
            key = tuple(row[k] for k in SCENARIO_COLUMNS)
            if (any(row[key] != value for key, value in self._v2_provenance.items())
                    or row["scenario_id"] != "/".join(key)
                    or row["record_id"] != record_id(GENERATOR_VERSION, key, row["assessment_date"])):
                raise ObservationDatabaseError("Research observation does not match the pinned V2 provenance.")
        if any(row["target_data_type"] != TARGET_TYPE or row["index_data_type"] != INDEX_TYPE
               for row in (*history, *research)):
            raise ObservationDatabaseError("Observation classification differs from the synthetic model-input contract.")

    def read_observations(self, start: date, cutoff: date) -> ObservationSnapshot:
        start, cutoff = calendar_date(start).date(), calendar_date(cutoff).date()
        if cutoff - start != timedelta(days=LOOKBACK_DAYS - 1):
            raise ObservationDatabaseError(f"Expected exactly {LOOKBACK_DAYS} contiguous observation dates.")
        self._target.check_configuration()
        tables = []
        if start <= HISTORICAL_END:
            tables += ["public.freight_observations", "public.data_sources"]
        if cutoff >= RESEARCH_START:
            tables += ["research.synthetic_freight_observations"]
        try:
            with psycopg.connect(
                self._target.url, autocommit=True, hostaddr="127.0.0.1", connect_timeout=5,
                options="-c default_transaction_read_only=on -c search_path=pg_catalog -c statement_timeout=30000",
                application_name="freightiq-research-observations",
            ) as connection, connection.transaction():
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                self._verify_role(connection, tables)
                history, research = self._read_windows(connection, start, cutoff)
        except psycopg.Error as error:
            raise ObservationDatabaseError(
                f"Isolated observation query failed ({error.sqlstate or 'connection unavailable'})."
            ) from None
        self._validate_provenance(history, research)
        frame = pd.DataFrame.from_records([*history, *research], columns=CONTRACT_COLUMNS)
        try:
            window = validate_window(frame, pd.Timestamp(start), pd.Timestamp(cutoff), self._registry)
        except ValueError as error:
            raise ObservationDatabaseError(f"Database observation window is incomplete or invalid: {error}") from None
        # Keep PostgreSQL Decimal values and optional source columns for the existing inference validator.
        frame = frame.set_index("record_id", drop=False).loc[window["record_id"]].reset_index(drop=True)
        source = DataSource.OFFLINE if research else DataSource.HISTORICAL
        return ObservationSnapshot(frame, source, PROVIDER_VERSION)
