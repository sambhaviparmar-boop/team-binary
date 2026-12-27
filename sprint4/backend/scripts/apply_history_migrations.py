"""Apply versioned Sprint 4 history migrations after an explicit identity check."""

from __future__ import annotations

import argparse
from pathlib import Path
import re

from dotenv import load_dotenv
import psycopg
from psycopg import sql

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False, interpolate=False)


def apply(database_url: str, expected_database: str, expected_system_identifier: int, schema: str) -> None:
    if not re.fullmatch(r"sprint4(?:_test)?", schema):
        raise SystemExit("Refusing an unapproved forecast-history schema name.")
    migration_dir = Path(__file__).resolve().parents[1] / "migrations"
    with psycopg.connect(database_url, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), (SELECT system_identifier FROM pg_control_system())")
            database_name, system_identifier = cursor.fetchone()
            if database_name != expected_database or system_identifier != expected_system_identifier:
                raise SystemExit("Database identity did not match the explicit expected target; migration not applied.")
            cursor.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))
            cursor.execute(sql.SQL("""
                CREATE TABLE IF NOT EXISTS {}.schema_migrations (
                    version text PRIMARY KEY,
                    applied_at timestamptz NOT NULL DEFAULT now()
                )
            """).format(sql.Identifier(schema)))
            for migration in sorted(migration_dir.glob("[0-9][0-9][0-9]_*.sql")):
                cursor.execute(sql.SQL("SELECT 1 FROM {}.schema_migrations WHERE version = %s").format(sql.Identifier(schema)), (migration.name,))
                if cursor.fetchone():
                    continue
                statement = migration.read_text(encoding="utf-8").replace("{{schema}}", sql.Identifier(schema).as_string(connection))
                cursor.execute(statement)
                cursor.execute(sql.SQL("INSERT INTO {}.schema_migrations (version) VALUES (%s)").format(sql.Identifier(schema)), (migration.name,))
            cursor.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO freightiq_sprint4_history").format(sql.Identifier(schema)))
            cursor.execute(sql.SQL("GRANT SELECT, INSERT ON {}.forecast_history TO freightiq_sprint4_history").format(sql.Identifier(schema)))
    print(f"Applied pending Sprint 4 history migrations to {database_name}/{schema} (system identifier verified).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--expected-database", required=True)
    parser.add_argument("--expected-system-identifier", required=True, type=int)
    parser.add_argument("--schema", choices=("sprint4", "sprint4_test"), required=True)
    args = parser.parse_args()
    import os

    url = os.environ.get("FREIGHTIQ_FORECAST_HISTORY_MIGRATION_DATABASE_URL")
    if not url:
        raise SystemExit("Set FREIGHTIQ_FORECAST_HISTORY_MIGRATION_DATABASE_URL in the migration environment.")
    apply(url, args.expected_database, args.expected_system_identifier, args.schema)
