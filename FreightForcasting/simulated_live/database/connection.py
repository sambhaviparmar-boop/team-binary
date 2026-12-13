"""Connect only to an explicitly approved, independently initialized research test database."""

from contextlib import contextmanager
from dataclasses import dataclass
import os

import psycopg
from psycopg.conninfo import conninfo_to_dict


TEST_DATABASE = "freightiq_research_test"
TABLES = ("ingestion_runs", "synthetic_freight_observations", "pipeline_execution_logs")


class ResearchTargetError(ValueError):
    pass


def connection_failure(error):
    """Classify connection rejection without returning credential-bearing details."""
    message = str(error).casefold()
    if (error.sqlstate and error.sqlstate.startswith(("28", "3D"))) or any(
        text in message for text in ("password authentication failed", "no password supplied",
                                     "no pg_hba.conf entry", "authentication method", "role ", "does not exist")
    ):
        return ResearchTargetError("Isolated research database authentication or configuration was rejected.")
    if not isinstance(error, psycopg.OperationalError):
        return ResearchTargetError("Isolated research database connection configuration was rejected.")
    # Keep typed SQLSTATE errors for the retry classifier.
    if error.sqlstate is not None:
        return type(error)("Isolated research connection failed.")
    return psycopg.OperationalError("Isolated research connection failed.")


@dataclass(frozen=True, repr=False)
class ResearchTarget:
    url: str
    system_id: str
    canonical_system_id: str

    @classmethod
    def from_environment(cls):
        return cls(*(os.environ.get(name, "") for name in (
            "FREIGHTIQ_RESEARCH_SYNC_URL", "FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID", "FREIGHTIQ_CANONICAL_SYSTEM_ID",
        )))

    def check_configuration(self):
        try:
            info = conninfo_to_dict(self.url)
        except (psycopg.Error, ValueError):
            raise ResearchTargetError("Invalid isolated research connection configuration.") from None
        port = info.get("port", "")
        if (info.get("host") != "127.0.0.1" or info.get("dbname") != TEST_DATABASE or not info.get("user")
                or set(info) - {"host", "port", "dbname", "user", "password", "sslmode"}
                or not port.isascii() or not port.isdecimal() or len(port) > 5
                or not 1024 <= int(port) <= 65535 or int(port) in (5432, 5433)
                or not all(value.isascii() and value.isdecimal() for value in (self.system_id, self.canonical_system_id))
                or self.system_id == self.canonical_system_id):
            raise ResearchTargetError("Configure a distinct isolated research database, port and cluster identity.")

    @contextmanager
    def connect(self, *, read_only_role=False):
        self.check_configuration()
        try:
            connection = psycopg.connect(
                self.url, hostaddr="127.0.0.1", autocommit=True, connect_timeout=5,
                options="-c default_transaction_read_only=on -c search_path=pg_catalog -c statement_timeout=30000",
                application_name="freightiq-research-sync",
            )
        except psycopg.Error as error:
            raise connection_failure(error) from None
        with connection:
            try:
                actual = connection.execute(
                    "SELECT current_database(), system_identifier::text FROM pg_control_system()"
                ).fetchone()
                if actual != (TEST_DATABASE, self.system_id):
                    raise ResearchTargetError("Connected database does not match the approved isolated identity.")
                role = connection.execute("""
                    SELECT NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls),
                           NOT pg_has_role(r.oid, d.datdba, 'MEMBER'),
                           NOT has_schema_privilege('research', 'CREATE'),
                           to_regclass('public.freight_observations') IS NULL
                    FROM pg_roles AS r JOIN pg_database AS d ON d.datname = current_database()
                    WHERE r.rolname = current_user
                """).fetchone()
                tables = TABLES + ("forecast_archive_runs", "freight_forecasts") if read_only_role else TABLES
                grants = connection.execute("""
                    SELECT bool_and(has_table_privilege(relation, 'SELECT') AND has_table_privilege(relation, 'INSERT') = %s
                                AND NOT (has_table_privilege(relation, 'UPDATE') OR has_table_privilege(relation, 'DELETE')
                                         OR has_table_privilege(relation, 'TRUNCATE')))
                    FROM unnest(%s::text[]) AS r(relation)
                """, (not read_only_role, [f"research.{table}" for table in tables])).fetchone()[0]
            except psycopg.OperationalError as error:
                raise connection_failure(error) from None
            except psycopg.Error:
                raise ResearchTargetError("Cannot verify isolated identity, schema or role permissions.") from None
            if role != (True, True, True, True) or not grants:
                raise ResearchTargetError("Use the approved research role for the requested access on an isolated test database.")
            yield connection
