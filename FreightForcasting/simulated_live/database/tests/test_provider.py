"""Verify the observation provider on a disposable, restored TimescaleDB fixture."""

import atexit
from contextlib import contextmanager
from datetime import date
from functools import lru_cache
import json
import os
from pathlib import Path
from socket import socket
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

import pandas as pd
from psycopg import sql
from psycopg.conninfo import make_conninfo

from FreightForcasting.freight_data import CANONICAL_SOURCE, CAPE_SOURCE, FREIGHT_QUERY, _database_url
from FreightForcasting.simulated_live.automation.config import WORKSPACE
from FreightForcasting.simulated_live.automation.observations import ObservationLedger, RollingV2Provider
from FreightForcasting.simulated_live.csv_provider import HistoricalCSVProvider
from FreightForcasting.simulated_live.database.connection import ResearchTarget, ResearchTargetError
from FreightForcasting.simulated_live.database.ledger_reader import read_snapshot
from FreightForcasting.simulated_live.database.provider import DatabaseObservationProvider, ObservationDatabaseError
from FreightForcasting.simulated_live.database.sync import synchronize
from FreightForcasting.simulated_live.forecast_contract import DataSource
from FreightForcasting.simulated_live.inference import forecast_window, snapshot_checksum, validate_window
from FreightForcasting.simulated_live.provider import DAY, ROOT

from test_schema import MIGRATION, TEST_DATABASE, checked_endpoint, connect, historical_snapshot, identity


def _login(owner, *, append=False):
    role = "fiq_provider_test_" + uuid4().hex[:12]
    password = uuid4().hex + uuid4().hex
    owner.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))
    privileges = (
        "GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO {}",
        "GRANT USAGE ON SCHEMA research TO {}",
        "GRANT SELECT ON research.synthetic_freight_observations TO {}",
    )
    if append:
        privileges += ("GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA research TO {}",)
    for statement in privileges:
        owner.execute(sql.SQL(statement).format(sql.Identifier(role)))
    return role, password


def _restore_history(target, source_url):
    schema = ROOT / "Data Collection/04_Database/sql/001_schema.sql"
    with target.transaction():
        target.execute(schema.read_text(encoding="utf-8"))
        with (connect(source_url) as source, source.transaction(),
              source.cursor() as source_cursor, target.cursor() as target_cursor):
            source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            for table in ("data_sources", "ports", "trade_lanes", "freight_observations"):
                relation = sql.Identifier("public", table)
                # COPY of the parent relation alone omits rows from TimescaleDB chunks.
                with (source_cursor.copy(sql.SQL("COPY (SELECT * FROM {}) TO STDOUT (FORMAT CSV)").format(relation)) as reader,
                      target_cursor.copy(sql.SQL("COPY {} FROM STDIN (FORMAT CSV)").format(relation)) as writer):
                    for data in reader:
                        writer.write(data)


def _verify_restored_history(owner, canonical):
    counts = owner.execute("""
        SELECT count(*), md5(string_agg(to_jsonb(f)::text, chr(10)
                          ORDER BY f.assessment_date, f.record_id COLLATE "C"))
        FROM public.freight_observations AS f
    """).fetchone()
    with owner.cursor() as cursor:
        cursor.execute(FREIGHT_QUERY, ([CANONICAL_SOURCE, CAPE_SOURCE], "synthetic"))
        rows = pd.DataFrame.from_records(cursor.fetchall(), columns=[col.name for col in cursor.description])
    window = validate_window(rows, pd.Timestamp("2021-01-01"), pd.Timestamp("2025-12-31"),
                             HistoricalCSVProvider().scenario_registry())
    if counts != canonical["combined"] or snapshot_checksum(window) != canonical["normalized"]:
        raise AssertionError("Isolated restoration does not match the canonical historical snapshot.")


def _check_concurrent_sync(provider, target, snapshot, origin):
    _, cutoff, start = forecast_window(origin, origin - DAY)
    original = provider._read_windows
    results = {}

    def commit_while_reader_is_open(connection, first, last):
        # The reader has already established its REPEATABLE READ view during the identity check.
        results.update(synchronize(target, snapshot, "once"))
        return original(connection, first, last)

    with patch.object(provider, "_read_windows", side_effect=commit_while_reader_is_open):
        try:
            provider.read_observations(start.date(), cutoff.date())
        except ObservationDatabaseError as error:
            if "missing date" not in str(error).lower() and "insufficient history" not in str(error).lower():
                raise
        else:
            raise AssertionError("The open reader saw the sync commit inside its existing snapshot.")
    new_view = provider.read_observations(start.date(), cutoff.date())
    if len(new_view.observations) != 360 or results["after"]["observations"]["stored_rows"] != len(snapshot.observations):
        raise AssertionError("A fresh reader did not see the complete synchronization commit.")
    return results


@lru_cache(maxsize=1)
def fixture():
    admin = os.environ["FREIGHTIQ_RESEARCH_TEST_URL"]
    cluster = os.environ["FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID"]
    checked_endpoint(admin, database=TEST_DATABASE)
    canonical_url = _database_url()
    checked_endpoint(canonical_url, database="freightiq", port=5432)
    canonical = historical_snapshot(canonical_url)
    print("Canonical before provider tests:", json.dumps(canonical), flush=True)
    owner = connect(admin)
    atexit.register(owner.close)
    if (identity(owner) != (TEST_DATABASE, cluster) or cluster == canonical["cluster"]
            or owner.execute("SELECT to_regclass('public.freight_observations')").fetchone()[0] is not None):
        raise ValueError("Provider tests require a fresh, explicitly verified disposable cluster.")
    owner.execute("SET default_transaction_read_only = off")
    with owner.transaction():
        owner.execute(MIGRATION.read_text(encoding="utf-8"))
        reader, reader_password = _login(owner)
        writer, writer_password = _login(owner, append=True)
    target = ResearchTarget(make_conninfo(admin, user=reader, password=reader_password), cluster, canonical["cluster"])
    writer_target = ResearchTarget(make_conninfo(admin, user=writer, password=writer_password), cluster, canonical["cluster"])
    provider = DatabaseObservationProvider(target)
    snapshot = read_snapshot()
    origin = date.fromisoformat(snapshot.manifest["last_observation_date"]) + DAY
    result = _check_concurrent_sync(provider, writer_target, snapshot, origin)
    # The existing Phase 4D.3 guard requires a test database without canonical freight.
    # Restore the historical fixture after that unchanged adapter has imported V2.
    _restore_history(owner, canonical_url)
    owner.execute(sql.SQL("GRANT SELECT ON public.freight_observations, public.data_sources TO {}").format(
        sql.Identifier(reader)
    ))
    _verify_restored_history(owner, canonical)
    ledger = ObservationLedger(WORKSPACE)
    historical = HistoricalCSVProvider()
    rolling = RollingV2Provider(historical, ledger, ledger.current())
    print(f"Isolated provider identity {TEST_DATABASE}/{cluster}, historical rows {canonical['combined'][0]}, "
          f"research rows {result['after']['observations']['stored_rows']}, latest origin {origin}", flush=True)
    return SimpleNamespace(owner=owner, provider=provider, target=target, writer_target=writer_target, admin=admin,
                           canonical_url=canonical_url, canonical=canonical, origin=origin, historical=historical,
                           rolling=rolling, concurrent=result,
                           research_rows=len(snapshot.observations))


def verify_canonical(fx):
    after = historical_snapshot(fx.canonical_url)
    print("Canonical after provider/parity tests:", json.dumps(after), flush=True)
    if after != fx.canonical or after["research"] or after["forecast_storage"]:
        raise AssertionError("Canonical history or relation inventory changed.")


@contextmanager
def omit_rows(owner, table, where, args):
    backup = sql.Identifier("provider_restore_" + uuid4().hex[:12])
    relation = sql.Identifier(*table.split("."))
    predicate = sql.SQL(where)  # Static predicate from a test; values are bound separately.
    owner.execute(sql.SQL("CREATE TEMP TABLE {} AS SELECT * FROM {} WHERE ").format(backup, relation) + predicate, args)
    try:
        owner.execute(sql.SQL("DELETE FROM {} WHERE ").format(relation) + predicate, args)
        yield
    finally:
        owner.execute(sql.SQL("INSERT INTO {} SELECT * FROM pg_temp.{}").format(relation, backup))
        owner.execute(sql.SQL("DROP TABLE pg_temp.{}").format(backup))


class DatabaseProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = fixture()
        cls.addClassCleanup(verify_canonical, cls.fx)

    def read(self, origin):
        _, cutoff, start = forecast_window(origin, origin - DAY)
        return self.fx.provider.read_observations(start.date(), cutoff.date())

    def test_historical_research_and_boundary_windows(self):
        for origin, historical in ((date(2025, 9, 1), 360), (date(2026, 1, 1), 360),
                                   (date(2026, 1, 15), 192), (self.fx.origin, 0)):
            with self.subTest(origin=origin):
                snapshot = self.read(origin)
                data = snapshot.observations
                self.assertEqual(len(data), 360)
                self.assertEqual(data["assessment_date"].max(), origin - DAY)
                self.assertEqual(data["assessment_date"].le(date(2025, 12, 31)).sum(), historical)
                self.assertEqual(snapshot.data_source_classification,
                                 DataSource.HISTORICAL if historical == 360 else DataSource.OFFLINE)

    def test_missing_historical_observation_fails_closed(self):
        with omit_rows(self.fx.owner, "public.freight_observations",
                       "assessment_date = %s AND vessel_class = %s AND destination_port = %s",
                       (date(2025, 8, 31), "Handymax", "Haldia")):
            with self.assertRaisesRegex(ObservationDatabaseError, "Missing scenario"):
                self.read(date(2025, 9, 1))

    def test_partial_and_stale_research_windows_fail_closed(self):
        cutoff = self.fx.origin - DAY
        for predicate, args, expected in (
            ("assessment_date = %s AND vessel_class = %s", (cutoff, "Handymax"), "Missing scenario"),
            ("assessment_date = %s", (cutoff,), "missing date"),
        ):
            with self.subTest(predicate=predicate):
                with omit_rows(self.fx.owner, "research.synthetic_freight_observations", predicate, args):
                    with self.assertRaisesRegex(ObservationDatabaseError, expected):
                        self.read(self.fx.origin)

    def test_duplicate_scenario_date_rejected(self):
        owner, origin = self.fx.owner, date(2025, 9, 1)
        owner.execute("CREATE TEMP TABLE provider_duplicate AS SELECT * FROM public.freight_observations "
                      "WHERE assessment_date = %s LIMIT 1", (origin - DAY,))
        identifier = "provider-duplicate-" + uuid4().hex
        try:
            owner.execute("UPDATE pg_temp.provider_duplicate SET record_id = %s", (identifier,))
            owner.execute("INSERT INTO public.freight_observations SELECT * FROM pg_temp.provider_duplicate")
            with self.assertRaisesRegex(ObservationDatabaseError, "Duplicate scenario-date"):
                self.read(origin)
        finally:
            owner.execute("DELETE FROM public.freight_observations WHERE record_id = %s", (identifier,))
            owner.execute("DROP TABLE pg_temp.provider_duplicate")

    def test_incorrect_registry_provenance_and_numeric_inputs(self):
        owner, origin = self.fx.owner, date(2025, 9, 1)
        identifier = owner.execute(
            "SELECT record_id FROM public.freight_observations WHERE assessment_date = %s LIMIT 1", (origin - DAY,)
        ).fetchone()[0]
        for field, invalid, expected in (
            ("vessel_class", "Unknown", "source or scenario provenance"),
            ("target_data_type", "observed", "classification differs"),
            ("freight_rate_usd_per_tonne", "NaN", "finite and positive"),
            ("bdi_proxy_value", "123456", "shared across scenarios"),
        ):
            with self.subTest(field=field):
                column = sql.Identifier(field)
                where = sql.SQL(" WHERE assessment_date = %s AND record_id = %s")
                previous = owner.execute(sql.SQL("SELECT {} FROM public.freight_observations").format(column) + where,
                                         (origin - DAY, identifier)).fetchone()[0]
                update = sql.SQL("UPDATE public.freight_observations SET {} = %s").format(column) + where
                try:
                    owner.execute(update, (invalid, origin - DAY, identifier))
                    with self.assertRaisesRegex(ObservationDatabaseError, expected):
                        self.read(origin)
                finally:
                    owner.execute(update, (previous, origin - DAY, identifier))

    def test_wrong_endpoint_unavailable_connection_and_unauthorized_roles(self):
        for target, expected in (
            (self.fx.writer_target, ObservationDatabaseError),
            (ResearchTarget(self.fx.admin, self.fx.target.system_id, self.fx.target.canonical_system_id),
             ObservationDatabaseError),
            (ResearchTarget(make_conninfo(self.fx.target.url, port=5432), self.fx.target.system_id,
                            self.fx.target.canonical_system_id), ResearchTargetError),
        ):
            with self.subTest(expected=expected):
                with self.assertRaises(expected):
                    DatabaseObservationProvider(target).read_observations(date(2026, 11, 1), date(2026, 11, 30))
        with socket() as listener:
            listener.bind(("127.0.0.1", 0))
            target = ResearchTarget(make_conninfo(self.fx.target.url, port=listener.getsockname()[1]),
                                    self.fx.target.system_id, self.fx.target.canonical_system_id)
            with self.assertRaisesRegex(ObservationDatabaseError, "connection unavailable"):
                DatabaseObservationProvider(target).read_observations(date(2026, 11, 1), date(2026, 11, 30))

    def test_repeatable_read_during_actual_sync(self):
        self.assertEqual(self.fx.concurrent["after"]["observations"]["stored_rows"], self.fx.research_rows)
        self.assertFalse(self.fx.concurrent["conflicts"])
