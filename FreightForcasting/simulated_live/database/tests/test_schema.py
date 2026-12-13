"""Integration tests for research_001 against an explicitly isolated test cluster."""

from copy import deepcopy
import csv
from datetime import date, datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import unittest
from uuid import uuid4

import pandas as pd
import psycopg
from psycopg import errors, sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb

from FreightForcasting.freight_data import CANONICAL_SOURCE, CAPE_SOURCE, FREIGHT_QUERY, _database_url
from FreightForcasting.simulated_live.automation.config import FROZEN, GENERATOR_VERSION
from FreightForcasting.simulated_live.csv_provider import HistoricalCSVProvider
from FreightForcasting.simulated_live.forecast_contract import RESEARCH_ONLY
from FreightForcasting.simulated_live.generate_extension import CSV_NAME
from FreightForcasting.simulated_live.inference import snapshot_checksum, validate_window
from FreightForcasting.simulated_live.provider import ROOT, UNRESOLVED, file_sha, object_sha, read_json


MIGRATION = Path(__file__).resolve().parents[1] / "sql" / "research_001_ledger.sql"
TABLES = {"ingestion_runs", "synthetic_freight_observations", "pipeline_execution_logs"}
TEST_DATABASE = "freightiq_research_test"
OBSERVATION = "synthetic_freight_observations"
EXECUTION = "pipeline_execution_logs"
INGESTION = "ingestion_runs"
OBS_NUMERIC = ("freight_rate_usd_per_tonne", "route_distance_nm", "bdi_proxy_value", "bpi_proxy_value")
DB_HASHES = {
    CANONICAL_SOURCE: (14608, "8e1d80fc6ffca3222d53bedb0b1f97e3"),
    CAPE_SOURCE: (7304, "098ce7eeb24e45aa5eabadc4b8b513ad"),
}


def checked_endpoint(url, *, database, port=None):
    params = conninfo_to_dict(url)
    lookup_keys = ("hostaddr", "service", "servicefile")
    host, database_name, endpoint_port = (params.get(k, "") for k in ("host", "dbname", "port"))
    if (host != "127.0.0.1" or database_name != database or any(k in params for k in lookup_keys)
            or not endpoint_port.isascii() or not endpoint_port.isdecimal()
            or (port is None and not 1024 <= int(endpoint_port) <= 65535)
            or (port is None and int(endpoint_port) in (5432, 5433))
            or (port is not None and int(endpoint_port) != port)):
        raise ValueError(f"Refusing unverified endpoint for {database}.")
    return int(endpoint_port)


def connect(url):
    # A fresh connection starts with writes disabled. Only the verified test connection
    # is enabled for writes, after a read-only identity check against the canonical cluster.
    return psycopg.connect(url, autocommit=True, connect_timeout=5, options="-c default_transaction_read_only=on")


def identity(connection):
    return connection.execute(
        "SELECT current_database(), system_identifier::text FROM pg_catalog.pg_control_system()"
    ).fetchone()


def historical_snapshot(url):
    with connect(url) as connection, connection.transaction():
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        db, cluster = identity(connection)
        if db != "freightiq":
            raise ValueError("Historical database identity does not match.")
        source_rows = connection.execute("""
            SELECT s.source_name, count(*),
                   md5(string_agg(to_jsonb(f)::text, chr(10) ORDER BY f.assessment_date, f.record_id COLLATE "C"))
            FROM public.freight_observations AS f JOIN public.data_sources AS s USING (source_id)
            GROUP BY s.source_name
        """).fetchall()
        combined = connection.execute("""
            SELECT count(*), md5(string_agg(to_jsonb(f)::text, chr(10)
                       ORDER BY f.assessment_date, f.record_id COLLATE "C"))
            FROM public.freight_observations AS f
        """).fetchone()
        cursor = connection.execute(FREIGHT_QUERY, ([CANONICAL_SOURCE, CAPE_SOURCE], "synthetic"))
        data = pd.DataFrame.from_records(cursor.fetchall(), columns=[col.name for col in cursor.description])
        window = validate_window(data, pd.Timestamp("2021-01-01"), pd.Timestamp("2025-12-31"),
                                 HistoricalCSVProvider().scenario_registry())
        public_tables = connection.execute("""
            SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = 'public' ORDER BY tablename
        """).fetchall()
        hypertables = connection.execute("""
            SELECT hypertable_schema, hypertable_name FROM timescaledb_information.hypertables ORDER BY 1, 2
        """).fetchall()
        research, forecast_storage = connection.execute("""
            SELECT to_regnamespace('research') IS NOT NULL,
                   EXISTS (SELECT 1 FROM pg_catalog.pg_class
                           WHERE relname IN ('freight_forecasts', 'forecast_distributions'))
        """).fetchone()
        return {
            "cluster": cluster, "sources": {name: (count, digest) for name, count, digest in source_rows},
            "combined": combined, "normalized": snapshot_checksum(window),
            "public_tables": public_tables, "hypertables": hypertables,
            "research": research, "forecast_storage": forecast_storage,
        }


class TargetGuardTests(unittest.TestCase):
    def test_rejects_canonical_and_ambiguous_write_targets(self):
        for url in (
            "host=127.0.0.1 port=5432 dbname=freightiq",
            "host=127.0.0.1 port=5432 dbname=freightiq_research_test",
            "host=127.0.0.1 port=5433 dbname=freightiq_research_test",
            "host=127.0.0.1 port=55432 dbname=freightiq",
            "host=127.0.0.1 port=55432 dbname=freightiq_research_test hostaddr=192.0.2.1",
            "host=127.0.0.1,127.0.0.1 port=55432 dbname=freightiq_research_test",
            "port=55432 dbname=freightiq_research_test",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                checked_endpoint(url, database=TEST_DATABASE)
        self.assertEqual(checked_endpoint("host=127.0.0.1 port=55432 dbname=freightiq_research_test",
                                          database=TEST_DATABASE), 55432)


class ResearchSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_url = os.environ.get("FREIGHTIQ_RESEARCH_TEST_URL")
        cluster = os.environ.get("FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID")
        if not test_url or not cluster or not cluster.isdecimal():
            raise RuntimeError("Set the explicit isolated test URL and Docker cluster system identifier.")
        checked_endpoint(test_url, database=TEST_DATABASE)
        cls.historical_url = _database_url()
        checked_endpoint(cls.historical_url, database="freightiq", port=5432)
        cls.before = historical_snapshot(cls.historical_url)
        print("Canonical before:", json.dumps(cls.before), flush=True)
        if (cls.before["sources"] != DB_HASHES
                or cls.before["combined"] != (21912, "c07903da040d71a4562e5ef536980e09")
                or cls.before["normalized"] != "8584b1283705cd257b7ad785f60fb1f628c42765945a792d1e886783c93d46e5"
                or len(cls.before["public_tables"]) != 10 or len(cls.before["hypertables"]) != 2
                or cls.before["research"] or cls.before["forecast_storage"]):
            raise ValueError("Historical baseline differs from the approved Phase 4D.1 evidence.")
        cls.addClassCleanup(cls.verify_historical_preserved)
        cls.connection = connect(test_url)
        cls.addClassCleanup(cls.connection.close)
        test_identity = identity(cls.connection)
        if (test_identity != (TEST_DATABASE, cluster) or cluster == cls.before["cluster"]
                or cls.connection.execute("SELECT to_regclass('public.freight_observations')").fetchone()[0] is not None):
            raise ValueError("Write target is not an empty, independently initialized test cluster.")
        print("Isolated write target:", test_identity, flush=True)
        cls.connection.execute("SET default_transaction_read_only = off")
        cls.migration = MIGRATION.read_text(encoding="utf-8")
        cls.migrate()

    @classmethod
    def verify_historical_preserved(cls):
        after = historical_snapshot(cls.historical_url)
        print("Canonical after:", json.dumps(after), flush=True)
        if cls.before != after:
            raise AssertionError("Historical fingerprints or schema inventory changed during isolated testing.")

    @classmethod
    def migrate(cls):
        with cls.connection.transaction():
            cls.connection.execute(cls.migration)

    def setUp(self):
        rollback = self.connection.transaction(force_rollback=True)
        rollback.__enter__()
        self.addCleanup(rollback.__exit__, None, None, None)

    def insert(self, table, values, *, ignore_existing=False):
        query = sql.SQL("INSERT INTO research.{} ({}) VALUES ({})").format(
            sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, values)),
            sql.SQL(", ").join(sql.Placeholder() for _ in values),
        )
        if ignore_existing:
            query += sql.SQL(" ON CONFLICT DO NOTHING")
        return self.connection.execute(query, list(values.values())).rowcount

    def reject(self, error, table, values, constraint=None):
        with self.assertRaises(error) as failure, self.connection.transaction():
            self.insert(table, values)
        if constraint:
            self.assertEqual(failure.exception.diag.constraint_name, constraint)

    def ingestion(self, **overrides):
        value = {
            "ingestion_run_id": uuid4(), "ledger_id": "test-ledger", "batch_kind": "observations",
            "source_digest": "1" * 64, "revision_id": "a" * 32,
            "coverage_start": date(2026, 1, 1), "coverage_end": date(2026, 1, 1),
            "started_at": "2026-12-07T00:15:00+05:30", "completed_at": "2026-12-07T00:15:03+05:30",
            "rows_read": 1, "rows_inserted": 1, "rows_matched": 0, "status": "success",
            "source_manifest": Jsonb({"fixture": True}),
        }
        return value | overrides

    def observation(self, **overrides):
        with (FROZEN / CSV_NAME).open(encoding="utf-8", newline="") as file:
            row = next(csv.DictReader(file))
        payload = json.loads(row["raw_payload"])
        value = {k: v for k, v in row.items() if k not in (*UNRESOLVED, "raw_payload")}
        value.update({k: Decimal(row[k]) for k in OBS_NUMERIC})
        value.update({k: payload[k] for k in ("generator_version", "configuration_sha256",
                                             "historical_boundary_sha256", "generation_lineage")})
        value.update(scenario_id=payload["scenario_identity"], row_sha256=object_sha(row),
                     raw_payload=Jsonb(payload), extreme_flag=row["extreme_flag"] == "t")
        ingestion = self.ingestion(source_digest=uuid4().hex * 2)
        self.insert(INGESTION, ingestion)
        return value | {"ingestion_run_id": ingestion["ingestion_run_id"]} | overrides

    def execution(self, *, status="success", retry_of=None):
        run_id = uuid4()
        payload = {
            "run_id": run_id.hex, "trigger": "scheduled", "status": status,
            "scheduled_at": "2026-12-07T00:15:00+05:30", "started_at_utc": "2026-12-06T18:45:00.084560+00:00",
            "observation_date": "2026-12-06", "forecast_origin": "2026-12-07", "generated_observations": 12,
            "forecast_rows": 24 if status == "success" else 0, "model_version": "freightiq-capesize-frozen-30-60-v1",
            "generator_version": GENERATOR_VERSION, "validation_status": "structural_pass",
            "forecast_status": RESEARCH_ONLY, "simulated_execution": False, "retry_of": retry_of.hex if retry_of else None,
        }
        if status != "running":
            payload["completed_at_utc"] = "2026-12-06T18:45:06.205120+00:00"
        if status == "failed":
            payload["error"] = {"type": "OSError", "detail": "fixture"}
        value = {k: v for k, v in payload.items()
                 if k not in ("run_id", "retry_of", "started_at_utc", "completed_at_utc", "observation_date", "error")}
        return value | {
            "run_id": run_id, "retry_of": retry_of, "started_at": payload["started_at_utc"],
            "completed_at": payload.get("completed_at_utc"), "observation_cutoff": payload["observation_date"],
            "payload": Jsonb(payload), "payload_sha256": object_sha(payload),
        }

    def test_exactly_three_ordinary_tables_and_replay_preserves_identity_and_data(self):
        query = """
            SELECT c.relname, c.oid, c.relkind FROM pg_catalog.pg_class AS c
            JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
            WHERE n.nspname = 'research' AND c.relkind <> 'i' ORDER BY 1
        """
        before = self.connection.execute(query).fetchall()
        self.assertEqual({name for name, _, _ in before}, TABLES)
        self.assertTrue(all(kind == "r" for _, _, kind in before))
        item = self.ingestion()
        self.insert(INGESTION, item)
        self.migrate()
        self.assertEqual(self.connection.execute(query).fetchall(), before)
        self.assertEqual(self.connection.execute("SELECT ingestion_run_id FROM research.ingestion_runs").fetchone()[0],
                         item["ingestion_run_id"])
        self.assertIsNone(self.connection.execute("SELECT to_regnamespace('_freightiq_research_001')").fetchone()[0])
        self.assertFalse(self.connection.execute(
            "SELECT EXISTS (SELECT 1 FROM timescaledb_information.hypertables WHERE hypertable_schema = 'research')"
        ).fetchone()[0])

    def test_incompatible_existing_definitions_fail_atomically(self):
        for statement in (
            "ALTER TABLE research.pipeline_execution_logs ADD COLUMN unexpected text",
            "ALTER TABLE research.synthetic_freight_observations DROP CONSTRAINT observations_scenario_date",
            "DROP INDEX research.ingestion_successful_batch",
            "CREATE TABLE research.unexpected (id integer)",
        ):
            with self.subTest(statement=statement), self.connection.transaction(force_rollback=True):
                self.connection.execute(statement)
                with self.assertRaisesRegex(errors.RaiseException, "schema is incompatible"):
                    self.migrate()
                self.assertIsNone(self.connection.execute(
                    "SELECT to_regnamespace('_freightiq_research_001')"
                ).fetchone()[0])
        self.migrate()

    def test_batch_uniqueness_allows_failed_attempts(self):
        self.insert(INGESTION, self.ingestion(status="failed", rows_inserted=0, error_code="fixture"))
        self.insert(INGESTION, self.ingestion(status="failed", rows_inserted=0, error_code="fixture"))
        self.insert(INGESTION, self.ingestion())
        self.reject(errors.UniqueViolation, INGESTION, self.ingestion(), "ingestion_successful_batch")

    def test_ingestion_rejects_invalid_counts_dates_status_and_digests(self):
        for key, bad in (
            ("rows_read", -1), ("rows_matched", -1), ("rows_inserted", -1), ("rows_inserted", 2),
            ("source_digest", "invalid"), ("revision_id", "X" * 32), ("status", "done"),
            ("coverage_start", "2026-01-02"), ("coverage_end", None), ("completed_at", None),
            ("completed_at", "2026-12-06T00:00:00Z"), ("started_at", "infinity"),
        ):
            with self.subTest(key=key, value=bad):
                self.reject(errors.CheckViolation, INGESTION, self.ingestion(**{key: bad}))

    def test_observation_precision_linkage_and_provenance(self):
        observation = self.observation()
        self.insert(OBSERVATION, observation)
        values = self.connection.execute("""
            SELECT freight_rate_usd_per_tonne, route_distance_nm, bdi_proxy_value, bpi_proxy_value,
                   target_data_type, raw_payload, ingestion_run_id, ingested_at
            FROM research.synthetic_freight_observations
        """).fetchone()
        self.assertEqual([v.as_tuple() for v in values[:4]], [observation[k].as_tuple() for k in OBS_NUMERIC])
        self.assertEqual(values[4:7], ("synthetic", observation["raw_payload"].obj, observation["ingestion_run_id"]))
        self.assertIsNotNone(values[-1])

    def test_observation_duplicate_keys_and_conflicts(self):
        observation = self.observation()
        self.insert(OBSERVATION, observation)
        # A test transaction compares the stored canonical digest after an ignored duplicate.
        self.assertEqual(self.insert(OBSERVATION, observation, ignore_existing=True), 0)
        digest = self.connection.execute("SELECT row_sha256 FROM research.synthetic_freight_observations").fetchone()[0]
        self.assertEqual(digest, observation["row_sha256"])
        conflict = observation | {"freight_rate_usd_per_tonne": Decimal("100.123456789"), "row_sha256": "3" * 64}
        self.reject(errors.UniqueViolation, OBSERVATION, conflict, "synthetic_freight_observations_pkey")
        # Both keys normally conflict together because the ID is deterministic. Exercise the
        # natural key alone in a rolled-back savepoint to verify it works independently.
        with self.connection.transaction(force_rollback=True):
            self.connection.execute(
                "ALTER TABLE research.synthetic_freight_observations DROP CONSTRAINT synthetic_freight_observations_pkey"
            )
            self.reject(errors.UniqueViolation, OBSERVATION, conflict, "observations_scenario_date")

    def test_observation_rejects_bad_units_dates_provenance_and_reference(self):
        observation = self.observation()
        for key, bad in (
            ("rate_unit", "USD/WMT"), ("assessment_date", "2025-12-31"), ("target_data_type", "observed"),
            ("index_data_type", "observed"), ("generator_version", "freightiq-sim-v1"),
            ("configuration_sha256", "X" * 64), ("historical_boundary_sha256", "X" * 64),
            ("generation_lineage", "forged"), ("row_sha256", ""), ("scenario_id", "unknown"),
            ("record_id", "unknown"), ("raw_payload", Jsonb({})),
        ):
            with self.subTest(key=key):
                self.reject(errors.CheckViolation, OBSERVATION, observation | {key: bad})
        self.reject(errors.ForeignKeyViolation, OBSERVATION, observation | {"ingestion_run_id": uuid4()})

    def test_observation_rejects_nonpositive_and_nonfinite_values(self):
        observation = self.observation()
        for key in OBS_NUMERIC:
            for bad in ("-1", "0", "NaN", "Infinity", "-Infinity"):
                with self.subTest(key=key, bad=bad):
                    self.reject(errors.CheckViolation, OBSERVATION, observation | {key: Decimal(bad)})

    def test_execution_preserves_success_failure_interruption_retry_and_timestamp_offsets(self):
        interrupted = self.execution(status="running")
        runs = [interrupted, self.execution(status="failed"), self.execution(retry_of=interrupted["run_id"])]
        for run in runs:
            self.insert(EXECUTION, run)
            row = self.connection.execute("""
                SELECT retry_of, status, scheduled_at, completed_at, payload, forecast_status, payload_sha256
                FROM research.pipeline_execution_logs WHERE run_id = %s
            """, (run["run_id"],)).fetchone()
            self.assertEqual(row[:3], (run["retry_of"], run["status"], datetime.fromisoformat(run["scheduled_at"])))
            expected_completed = datetime.fromisoformat(run["completed_at"]) if run["completed_at"] else None
            self.assertEqual(row[3:], (expected_completed, run["payload"].obj, RESEARCH_ONLY, run["payload_sha256"]))

    def test_execution_rejects_bad_status_timing_counts_and_classification(self):
        run = self.execution()
        payload = deepcopy(run["payload"].obj)
        payload["forecast_status"] = "OPERATIONAL"
        for key, bad in (
            ("status", "interrupted"), ("completed_at", "2026-12-06T00:00:00Z"), ("completed_at", None),
            ("forecast_origin", "2026-12-08"), ("forecast_rows", -1), ("generated_observations", -1),
            ("payload_sha256", "X" * 64), ("forecast_status", "OPERATIONAL"), ("payload", Jsonb(payload)),
            ("retry_of", run["run_id"]), ("validation_status", "unknown"),
        ):
            with self.subTest(key=key):
                self.reject(errors.CheckViolation, EXECUTION, run | {key: bad})

    def test_write_error_rolls_back_entire_batch(self):
        run = self.ingestion()
        with self.assertRaises(errors.CheckViolation), self.connection.transaction():
            self.insert(INGESTION, run)
            self.insert(EXECUTION, self.execution() | {"forecast_rows": -1})
        self.assertEqual(self.connection.execute("SELECT count(*) FROM research.ingestion_runs").fetchone()[0], 0)

    def test_research_grants_are_read_only_or_append_only_as_assigned(self):
        self.connection.execute("CREATE TABLE public.research_acl_test_history (id integer)")
        for role in ("fiq_test_unrelated", "fiq_test_reader", "fiq_test_writer"):
            self.connection.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
        self.connection.execute("GRANT USAGE ON SCHEMA research TO fiq_test_reader, fiq_test_writer")
        self.connection.execute("GRANT SELECT ON research.synthetic_freight_observations TO fiq_test_reader")
        self.connection.execute("GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA research TO fiq_test_writer")
        self.connection.execute("GRANT SELECT ON public.research_acl_test_history TO fiq_test_reader")
        self.migrate()
        for role, allowed in (
            ("fiq_test_unrelated", (False, False, False, False, False)),
            ("fiq_test_reader", (True, True, False, False, True)),
            ("fiq_test_writer", (True, True, True, True, False)),
        ):
            self.assertEqual(self.connection.execute("""
                SELECT has_schema_privilege(%s, 'research', 'USAGE'),
                       has_table_privilege(%s, 'research.synthetic_freight_observations', 'SELECT'),
                       has_table_privilege(%s, 'research.ingestion_runs', 'SELECT'),
                       has_table_privilege(%s, 'research.ingestion_runs', 'INSERT'),
                       has_table_privilege(%s, 'public.research_acl_test_history', 'SELECT')
            """, (role,) * 5).fetchone(), allowed)
        self.connection.execute("SET LOCAL ROLE fiq_test_writer")
        self.insert(OBSERVATION, self.observation())
        for forbidden in ("UPDATE research.ingestion_runs SET rows_read = 0",
                          "DELETE FROM research.ingestion_runs",
                          "TRUNCATE research.ingestion_runs",
                          "CREATE TABLE research.writer_created (id integer)",
                          "INSERT INTO public.research_acl_test_history VALUES (1)"):
            with self.subTest(forbidden=forbidden), self.assertRaises(errors.InsufficientPrivilege), self.connection.transaction():
                self.connection.execute(forbidden)
        self.connection.execute("SET LOCAL ROLE fiq_test_reader")
        self.assertEqual(self.connection.execute(
            "SELECT count(*) FROM research.synthetic_freight_observations"
        ).fetchone()[0], 1)
        with self.assertRaises(errors.InsufficientPrivilege), self.connection.transaction():
            self.connection.execute("SELECT * FROM research.ingestion_runs")
        self.reject(errors.InsufficientPrivilege, EXECUTION, self.execution())
        self.connection.execute("SET LOCAL ROLE fiq_test_unrelated")
        with self.assertRaises(errors.InsufficientPrivilege), self.connection.transaction():
            self.connection.execute("SELECT * FROM research.ingestion_runs")

    def test_protected_file_checksums(self):
        audit = read_json(ROOT / "FreightForcasting/data/simulated_live/phase_4b/integrity.json")["protected_file_sha256"]
        self.assertEqual(len(audit), 92)
        self.assertEqual([path for path, record in audit.items()
                          if file_sha(ROOT / path) != record["after"]], [])
