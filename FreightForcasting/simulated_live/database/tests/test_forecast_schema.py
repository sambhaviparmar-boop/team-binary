"""Isolated migration, role and constraint tests for research_002."""

import atexit
from functools import lru_cache
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from uuid import uuid4

from psycopg import errors, sql
from psycopg.conninfo import make_conninfo

from FreightForcasting.freight_data import _database_url
from FreightForcasting.simulated_live.database.connection import ResearchTarget
from FreightForcasting.simulated_live.database.forecast_ledger_reader import read_forecast_publications
from FreightForcasting.simulated_live.database.forecast_sync import synchronize_forecasts
from FreightForcasting.simulated_live.database.ledger_reader import read_snapshot
from FreightForcasting.simulated_live.database.sync import synchronize

from test_schema import DB_HASHES, MIGRATION, TEST_DATABASE, checked_endpoint, connect, historical_snapshot, identity


FORECAST_MIGRATION = Path(__file__).resolve().parents[1] / "sql/research_002_forecasts.sql"


def apply_forecast_migration(owner):
    with owner.transaction():
        owner.execute(FORECAST_MIGRATION.read_text(encoding="utf-8"))


def _role(owner, admin_url, cluster, canonical_id, statements):
    role_name = "fiq_archive_test_" + uuid4().hex[:12]
    role = sql.Identifier(role_name)
    password = uuid4().hex + uuid4().hex
    owner.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(role, sql.Literal(password)))
    for grant in (
        "GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO {}",
        "GRANT USAGE ON SCHEMA research TO {}", *statements,
    ):
        owner.execute(sql.SQL(grant).format(role))
    return ResearchTarget(make_conninfo(admin_url, user=role_name, password=password), cluster, canonical_id)


@lru_cache(maxsize=1)
def fixture(workspace=None):
    admin_url = os.environ["FREIGHTIQ_RESEARCH_TEST_URL"]
    cluster = os.environ["FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID"]
    checked_endpoint(admin_url, database=TEST_DATABASE)
    canonical_url = _database_url()
    checked_endpoint(canonical_url, database="freightiq", port=5432)
    canonical = historical_snapshot(canonical_url)
    if (canonical["sources"] != DB_HASHES or canonical["combined"] != (21912, "c07903da040d71a4562e5ef536980e09")
            or canonical["normalized"] != "8584b1283705cd257b7ad785f60fb1f628c42765945a792d1e886783c93d46e5"
            or canonical["research"] or canonical["forecast_storage"]):
        raise AssertionError("Canonical read-only baseline differs from the approved fingerprints.")
    print("Canonical before archive tests:", json.dumps(canonical), flush=True)
    owner = connect(admin_url)
    atexit.register(owner.close)
    if (identity(owner) != (TEST_DATABASE, cluster) or cluster == canonical["cluster"]
            or owner.execute("SELECT to_regclass('public.freight_observations')").fetchone()[0] is not None):
        raise ValueError("Archive tests require a verified separate disposable cluster.")
    owner.execute("SET default_transaction_read_only = off")
    with owner.transaction():
        owner.execute(MIGRATION.read_text(encoding="utf-8"))
    apply_forecast_migration(owner)
    base_sync = _role(owner, admin_url, cluster, canonical["cluster"], (
        "GRANT SELECT, INSERT ON research.ingestion_runs, research.synthetic_freight_observations, "
        "research.pipeline_execution_logs TO {}",
    ))
    archive_writer = _role(owner, admin_url, cluster, canonical["cluster"], (
        "GRANT SELECT, INSERT ON research.freight_forecasts, research.forecast_archive_runs TO {}",
        "GRANT SELECT ON research.pipeline_execution_logs TO {}",
    ))
    worker = _role(owner, admin_url, cluster, canonical["cluster"], (
        "GRANT SELECT, INSERT ON research.ingestion_runs, research.synthetic_freight_observations, "
        "research.pipeline_execution_logs, research.freight_forecasts, research.forecast_archive_runs TO {}",
    ))
    projection_reader = _role(owner, admin_url, cluster, canonical["cluster"], (
        "GRANT SELECT ON research.sprint3_forecast_projection TO {}",
    ))
    sync = synchronize(base_sync, read_snapshot(workspace) if workspace else read_snapshot(), "once")
    publications = read_forecast_publications(workspace) if workspace else read_forecast_publications()
    if len(publications) < 2:
        raise AssertionError("The first two sealed research publications must be present.")
    print("Archive cluster:", cluster, "upstream observations:", sync["after"]["observations"]["stored_rows"],
          "sealed origins:", [p.metadata["forecast_origin"].isoformat() for p in publications], flush=True)
    return SimpleNamespace(owner=owner, base_sync=base_sync, writer=archive_writer, reader=projection_reader, worker=worker,
                           canonical=canonical, canonical_url=canonical_url, publications=publications,
                           admin=ResearchTarget(admin_url, cluster, canonical["cluster"]))


def verify_canonical(fx):
    after = historical_snapshot(fx.canonical_url)
    print("Canonical after archive tests:", json.dumps(after), flush=True)
    if after != fx.canonical:
        raise AssertionError("Canonical history or schema inventory changed.")


def counts(owner):
    return owner.execute("""
        SELECT (SELECT count(*) FROM research.freight_forecasts),
               (SELECT count(*) FROM research.forecast_archive_runs WHERE status = 'success'),
               (SELECT count(*) FROM research.forecast_archive_runs WHERE status = 'failed')
    """).fetchone()


def empty_archive(owner):
    owner.execute("TRUNCATE research.freight_forecasts, research.forecast_archive_runs")


class ForecastSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = fixture()

    def setUp(self):
        empty_archive(self.fx.owner)

    def test_migration_replay_preserves_table_ids_rows_and_projection(self):
        owner = self.fx.owner
        query = """
            SELECT relname, oid, relkind FROM pg_class WHERE relnamespace = 'research'::regnamespace
            AND relname IN ('freight_forecasts','forecast_archive_runs','sprint3_forecast_projection') ORDER BY 1
        """
        before = owner.execute(query).fetchall()
        self.assertEqual([r[2] for r in before], ["r", "r", "v"])
        synchronize_forecasts(self.fx.writer, self.fx.publications)
        apply_forecast_migration(owner)
        self.assertEqual(owner.execute(query).fetchall(), before)
        self.assertEqual(counts(owner), (24 * len(self.fx.publications), len(self.fx.publications), 0))
        self.assertIsNone(owner.execute("SELECT to_regnamespace('_freightiq_forecast_002')").fetchone()[0])

    def test_incompatible_schema_aborts_atomic_replay(self):
        owner = self.fx.owner
        for statement in (
            "ALTER TABLE research.freight_forecasts ADD COLUMN unexpected text",
            "DROP INDEX research.forecast_archive_successful_origin",
            "DROP VIEW research.sprint3_forecast_projection",
        ):
            with self.subTest(statement=statement), owner.transaction(force_rollback=True):
                owner.execute(statement)
                with self.assertRaisesRegex(errors.RaiseException, "incompatible"):
                    apply_forecast_migration(owner)
                self.assertIsNone(owner.execute("SELECT to_regnamespace('_freightiq_forecast_002')").fetchone()[0])

    def test_schema_rejects_nonfinite_quantiles_and_invalid_publication_identity(self):
        synchronize_forecasts(self.fx.writer, self.fx.publications)
        owner = self.fx.owner
        for update in ("q90 = 'NaN'::numeric", "q90 = 'Infinity'::numeric", "q10 = 0", "q90 = q10 / 2",
                       "target_date = forecast_origin", "observation_cutoff = forecast_origin", "horizon_days = 20",
                       "forecast_status = 'OPERATIONAL'"):
            with self.subTest(update=update), self.assertRaises(errors.CheckViolation), owner.transaction():
                owner.execute(sql.SQL("UPDATE research.freight_forecasts SET " + update))
        self.assertEqual(counts(owner)[0], 24 * len(self.fx.publications))
