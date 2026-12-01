"""Resolve and append the checksummed Capesize research snapshot in one transaction."""

import argparse
import csv
import hashlib
import io
import json
import sys
from datetime import date
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from capesize.generate_capesize_data import CANONICAL, HERE, MANIFEST, load_config
from capesize.validate_capesize_data import validate
from db_config import get_database_url
from ingest_freight_csv import parse_decimal, parse_flag, table_fingerprint

COLUMNS = (
    "assessment_date", "record_id", "source_id", "lane_id", "route_id", "origin_port",
    "destination_port", "commodity", "vessel_class", "freight_rate_usd_per_tonne",
    "rate_unit", "route_distance_nm", "bdi_proxy_value", "bpi_proxy_value",
    "target_data_type", "index_data_type", "extreme_flag", "source_reference",
    "assumptions_notes", "raw_payload",
)


def original_fingerprint(cur, source_name):
    cur.execute("""
        SELECT count(*), md5(string_agg(to_jsonb(f)::text, chr(10)
                        ORDER BY f.assessment_date, f.record_id COLLATE "C"))
        FROM freight_observations f JOIN data_sources s USING (source_id)
        WHERE s.source_name = %s AND s.dataset_type = 'synthetic'
    """, (source_name,))
    return cur.fetchone()


def resolve_lanes(cur, config, source_id):
    lanes = {}
    for scenario in config["scenarios"]:
        route = scenario["trade_lane_route_id"]
        cur.execute("""
            SELECT o.port_id, d.port_id FROM ports o CROSS JOIN ports d
            WHERE (o.port_name, o.country) = (%s, %s) AND (d.port_name, d.country) = (%s, %s)
        """, (config["origin_port"], config["origin_country"],
              scenario["destination_port"], config["destination_country"]))
        ports = cur.fetchone()
        if ports is None:
            raise ValueError(f"Missing existing port mapping for {route}.")
        commodity = scenario["commodity"].replace("_", " ").capitalize()
        vessel = config["vessel_class"]
        cur.execute("""
            SELECT lane_id, origin_port_id, destination_port_id, commodity,
                   vessel_class, direct_fixture_evidence, source_id
            FROM trade_lanes WHERE route_id = %s
        """, (route,))
        existing = cur.fetchone()
        expected_id = scenario["lane_id"]
        if existing is None:
            if expected_id is not None:
                raise ValueError(f"Required existing lane {route} is missing.")
            cur.execute("""
                INSERT INTO trade_lanes
                    (route_id, origin_port_id, destination_port_id, commodity, vessel_class,
                     feasibility_status, direct_fixture_evidence, source_id, notes)
                VALUES (%s, %s, %s, %s, %s, %s, FALSE, %s,
                        'Conditional coal research candidate. Verify hull, draft and terminal conditions.')
                RETURNING lane_id
            """, (route, *ports, commodity, vessel, scenario["feasibility_status"], source_id))
            lane_id = cur.fetchone()[0]
        else:
            lane_id = existing[0]
            if (existing[1:6] != (*ports, commodity, vessel, False)
                    or (expected_id is not None and lane_id != expected_id)
                    or (expected_id is None and existing[6] != source_id)):
                raise ValueError(f"Conflicting lane definition for {route}.")
        cur.execute("""
            SELECT distance_nm, method, distance_status, source_id, valid_from
            FROM lane_distances WHERE lane_id = %s
        """, (lane_id,))
        distances = cur.fetchall()
        if not distances and expected_id is None:
            cur.execute("""
                SELECT ld.distance_nm, ld.method, ld.distance_status, ld.source_id, ld.valid_from
                FROM lane_distances ld JOIN trade_lanes tl USING (lane_id)
                WHERE tl.route_id = 'HAY-VIZ-THERMAL-PMX' AND tl.origin_port_id = %s
                  AND tl.destination_port_id = %s AND ld.distance_status = 'derived'
                  AND ld.distance_nm = %s
            """, (*ports, scenario["route_distance_nm"]))
            distances = cur.fetchall()
            if len(distances) != 1:
                raise ValueError(f"Expected one verified proxy mapping for {route}.")
            cur.execute("""
                INSERT INTO lane_distances
                    (lane_id, distance_nm, method, distance_status, source_id, valid_from, notes)
                VALUES (%s, %s, %s, %s, %s, %s, 'Reused same-port-pair derived proxy.')
            """, (lane_id, *distances[0]))
        if (len(distances) != 1 or distances[0][0] != scenario["route_distance_nm"]
                or distances[0][2] != "derived"):
            raise ValueError(f"Conflicting distance mapping for {route}.")
        lanes[route] = lane_id
    return lanes


def stage_rows(cur, rows, source_id, lanes):
    cur.execute("CREATE TEMP TABLE staged_capesize (LIKE freight_observations) ON COMMIT DROP")
    cur.execute("ALTER TABLE staged_capesize ALTER COLUMN imported_at DROP NOT NULL")
    columns = sql.SQL(", ").join(map(sql.Identifier, COLUMNS))
    with cur.copy(sql.SQL("COPY staged_capesize ({}) FROM STDIN").format(columns)) as copy:
        for row in rows:
            rid = row["record_id"]
            payload = json.loads(row["raw_payload"])
            values = dict(row, assessment_date=date.fromisoformat(row["assessment_date"]),
                          source_id=source_id, lane_id=lanes[payload["trade_lane_route_id"]],
                          extreme_flag=parse_flag(row["extreme_flag"], rid), raw_payload=Jsonb(row))
            for name in ("freight_rate_usd_per_tonne", "route_distance_nm", "bdi_proxy_value", "bpi_proxy_value"):
                values[name] = parse_decimal(row[name], name, rid)
            copy.write_row([values[name] for name in COLUMNS])
    return columns


def ingest(url, expected_baseline, expected_database=None):
    config = load_config()
    original, cape = validate()
    manifest = json.loads((HERE / MANIFEST).read_text(encoding="utf-8"))
    name = config["dataset_name"] + ".csv"
    csv_bytes = (HERE / name).read_bytes()
    rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8"), newline="")))
    if hashlib.sha256(csv_bytes).hexdigest() != manifest["csv_sha256"] or len(rows) != len(cape):
        raise ValueError("Research input changed before staging.")
    notes = (
        f"Conditional Capesize research scenarios. CSV SHA-256: {manifest['csv_sha256']}. "
        f"Canonical input SHA-256: {config['canonical_sha256']}. Synthetic freight and shared synthetic BDI/BPI proxies."
    )
    with psycopg.connect(url, connect_timeout=5) as conn, conn.cursor() as cur:
        cur.execute("SELECT current_database()")
        database = cur.fetchone()[0]
        if expected_database is not None and database != expected_database:
            raise ValueError(f"Expected database {expected_database}, connected to {database}.")
        cur.execute("SET LOCAL lock_timeout = '15s'")
        cur.execute("SET LOCAL TIME ZONE 'UTC'")
        cur.execute("""LOCK TABLE freight_observations, trade_lanes, lane_distances,
                      data_sources, ports, berths IN SHARE ROW EXCLUSIVE MODE""")
        baseline = original_fingerprint(cur, CANONICAL.name)
        if baseline != (len(original), expected_baseline):
            raise ValueError(f"Calibrated database rows differ from the verified restore: {baseline}.")
        protected = {name: table_fingerprint(cur, name) for name in ("ports", "berths")}
        cur.execute("""
            SELECT source_id, publisher, units, frequency, coverage_start, coverage_end, provenance_notes
            FROM data_sources WHERE source_name = %s AND dataset_type = 'synthetic'
        """, (name,))
        existing = cur.fetchone()
        metadata = ("FreightIQ team", "USD/DMT", "daily", date.fromisoformat(config["start_date"]),
                    date.fromisoformat(config["end_date"]), notes)
        if existing is None:
            cur.execute("""
                INSERT INTO data_sources
                    (source_name, dataset_type, publisher, units, frequency, coverage_start, coverage_end, provenance_notes)
                VALUES (%s, 'synthetic', %s, %s, %s, %s, %s, %s) RETURNING source_id
            """, (name, *metadata))
            source_id = cur.fetchone()[0]
        else:
            source_id = existing[0]
            if existing[1:] != metadata:
                raise ValueError("Conflicting Capesize source provenance.")
        lanes = resolve_lanes(cur, config, source_id)
        columns = stage_rows(cur, rows, source_id, lanes)
        cur.execute("""
            SELECT f.record_id FROM freight_observations f JOIN staged_capesize s USING (record_id)
            WHERE (to_jsonb(f) - 'imported_at') IS DISTINCT FROM (to_jsonb(s) - 'imported_at')
            UNION ALL
            SELECT f.record_id FROM freight_observations f JOIN staged_capesize s
                USING (assessment_date, route_id, vessel_class, commodity)
            WHERE (to_jsonb(f) - 'imported_at') IS DISTINCT FROM (to_jsonb(s) - 'imported_at')
            LIMIT 1
        """)
        collision = cur.fetchone()
        if collision:
            raise ValueError(f"Conflicting duplicate freight record: {collision[0]}.")
        cur.execute(sql.SQL("""
            INSERT INTO freight_observations ({cols})
            SELECT {cols} FROM staged_capesize s
            WHERE NOT EXISTS (
                SELECT 1 FROM freight_observations f
                WHERE (f.assessment_date, f.record_id) = (s.assessment_date, s.record_id)
            )
        """).format(cols=columns))
        inserted = cur.rowcount
        cur.execute("SELECT vessel_class, count(*) FROM freight_observations GROUP BY 1 ORDER BY 1")
        counts = dict(cur.fetchall())
        expected = dict(original["vessel_class"].value_counts())
        expected.update(cape["vessel_class"].value_counts())
        if counts != expected:
            raise ValueError(f"Unexpected final freight counts: {counts}.")
        scenario_columns = ["route_id", "vessel_class", "commodity"]
        expected_scenarios = {
            (*key, int(count))
            for frame in (original, cape)
            for key, count in frame.groupby(scenario_columns).size().items()
        }
        cur.execute("""
            SELECT route_id, vessel_class, commodity, count(*)
            FROM freight_observations GROUP BY 1, 2, 3
            HAVING count(DISTINCT assessment_date) = count(*)
        """)
        if set(cur.fetchall()) != expected_scenarios:
            raise ValueError("Forecasting scenarios have missing or duplicate daily observations.")
        cur.execute("""
            SELECT count(*) FROM freight_observations f
            LEFT JOIN data_sources s USING (source_id)
            LEFT JOIN trade_lanes l USING (lane_id)
            WHERE s.source_id IS NULL OR l.lane_id IS NULL
        """)
        if cur.fetchone()[0] != 0:
            raise ValueError("Freight observations have unresolved source or lane foreign keys.")
        cur.execute("SELECT count(*) FROM freight_observations WHERE source_id = %s", (source_id,))
        if cur.fetchone()[0] != len(cape) or original_fingerprint(cur, CANONICAL.name) != baseline:
            raise ValueError("Source coverage changed or original observations were modified.")
        for table, fingerprint in protected.items():
            if table_fingerprint(cur, table) != fingerprint:
                raise ValueError(f"Protected table changed: {table}.")
        if inserted:
            cur.execute("""
                INSERT INTO ingestion_runs
                    (source_id, file_name, status, rows_read, rows_attempted, finished_at)
                VALUES (%s, %s, 'success', %s, %s, now())
            """, (source_id, name, len(rows), len(rows)))
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    print(f"Inserted {inserted:,} Capesize rows. Source {source_id}; lanes {lanes}.")
    print(f"Vessel counts: {counts}. Scenarios: {len(expected_scenarios)}. Original fingerprint: {baseline[1]}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-baseline", required=True, help="Original observation fingerprint verified from the restored archive.")
    parser.add_argument("--expected-database", required=True, help="Require an exact target database name.")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        parser.error("Append requires explicit --apply and approval for the target database.")
    try:
        ingest(get_database_url(), args.expected_baseline, args.expected_database)
    except psycopg.OperationalError:
        sys.exit("Database connection failed. Check the configured endpoint and database availability.")


if __name__ == "__main__":
    main()
