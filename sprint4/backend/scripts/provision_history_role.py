"""Create or rotate the least-privilege Sprint 4 forecast-history login."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

import psycopg
from psycopg import sql

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False, interpolate=False)


ROLE = "freightiq_sprint4_history"


def provision(database_url: str, password: str, expected_database: str, expected_system_identifier: int) -> None:
    if len(password) < 32:
        raise SystemExit("The history application password must contain at least 32 characters.")
    with psycopg.connect(database_url, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), (SELECT system_identifier FROM pg_control_system())")
            database_name, system_identifier = cursor.fetchone()
            if database_name != expected_database or system_identifier != expected_system_identifier:
                raise SystemExit("Database identity did not match the explicit expected target; role not changed.")
            cursor.execute("SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls FROM pg_roles WHERE rolname = %s", (ROLE,))
            existing = cursor.fetchone()
            if existing is None:
                cursor.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(ROLE), sql.Literal(password)))
            else:
                if any(existing):
                    raise SystemExit("Existing history role has elevated attributes; refusing to modify it.")
                cursor.execute(sql.SQL("ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}").format(sql.Identifier(ROLE), sql.Literal(password)))
            cursor.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(expected_database), sql.Identifier(ROLE)))
    print("Provisioned the scoped Sprint 4 history application role on the verified isolated database; password not displayed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--expected-database", required=True)
    parser.add_argument("--expected-system-identifier", required=True, type=int)
    args = parser.parse_args()
    url = os.environ.get("FREIGHTIQ_FORECAST_HISTORY_MIGRATION_DATABASE_URL")
    password = os.environ.get("FREIGHTIQ_FORECAST_HISTORY_APP_PASSWORD")
    if not url or not password:
        raise SystemExit("Set the migration URL and app password through the protected local environment.")
    provision(url, password, args.expected_database, args.expected_system_identifier)
