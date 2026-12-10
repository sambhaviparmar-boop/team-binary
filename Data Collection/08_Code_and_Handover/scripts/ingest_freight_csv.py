import argparse
import csv
import hashlib
import json
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from db_config import get_database_url


CALIBRATED_FILENAME = "FreightIQ_Freight_Forecasting_2021_2025_Calibrated.csv"
PROTECTED_TABLES = (
    "ports", "berths", "trade_lanes", "lane_distances",
    "market_observations", "coal_trade_volumes", "validation_results",
)
REPLACEMENT_TABLES = (*PROTECTED_TABLES, "freight_observations", "data_sources", "ingestion_runs")


def parse_flag(value, record_id):
    token = clean_text(value).lower()
    if token in ("t", "true", "1", "yes"):
        return True
    if token in ("f", "false", "0", "no", ""):
        return False
    raise ValueError(f"Invalid extreme_flag in record {record_id}: {value!r}")


def clean_text(value):
    if value is None:
        return ""
    return str(value).strip()


def parse_raw_payload(row, record_id):
    raw_payload = clean_text(row.get("raw_payload"))
    if not raw_payload:
        raise ValueError(
            f"Missing raw_payload JSON in record {record_id}; "
            "country fields are unavailable."
        )

    try:
        payload = json.loads(raw_payload)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Invalid raw_payload JSON in record {record_id}: {error.msg}"
        ) from error

    if not isinstance(payload, dict):
        raise ValueError(
            f"Invalid raw_payload in record {record_id}: expected a JSON object."
        )
    return payload


def extract_country(row, field, record_id, payload=None):
    country = clean_text(row.get(field))
    if country:
        return country

    if payload is None:
        payload = parse_raw_payload(row, record_id)

    country = clean_text(payload.get(field))
    if not country:
        raise ValueError(
            f"Missing {field} in record {record_id}; "
            "the CSV field and raw_payload value are both empty."
        )
    return country


def parse_decimal(value, field, record_id):
    if value is None or not str(value).strip():
        return None

    try:
        number = Decimal(str(value).strip())
    except InvalidOperation as error:
        raise ValueError(
            f"Invalid numeric value for {field} in record {record_id}: "
            f"{value!r}"
        ) from error

    if not number.is_finite():
        raise ValueError(
            f"Invalid numeric value for {field} in record {record_id}: "
            f"{value!r}"
        )
    return number


def optional_decimal(row, column, payload, payload_field, record_id):
    value = clean_text(row.get(column))
    if not value and payload is not None:
        value = payload.get(payload_field)
    return parse_decimal(value, column, record_id)


def row_payload_if_needed(row, record_id):
    country_missing = any(
        not clean_text(row.get(field))
        for field in ("origin_country", "destination_country")
    )
    index_values_missing = any(
        not clean_text(row.get(column))
        for column in ("bdi_proxy_value", "bpi_proxy_value")
    )

    if country_missing or (
        index_values_missing and clean_text(row.get("raw_payload"))
    ):
        return parse_raw_payload(row, record_id)
    return None


def validate_csv(path):
    required = {
        "record_id", "assessment_date",
        "origin_port", "destination_port",
        "route_id", "commodity", "vessel_class",
        "freight_rate_usd_per_tonne",
    }

    row_count = 0
    coverage_start = None
    coverage_end = None
    keys = set()

    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if len(reader.fieldnames or []) != len(set(reader.fieldnames or [])):
            raise ValueError("CSV contains duplicate column names.")
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Missing columns: {sorted(missing)}")

        for row in reader:
            row_count += 1
            record_id = clean_text(row.get("record_id")) or f"row {row_count + 1}"
            if None in row or None in row.values():
                raise ValueError(f"Invalid CSV field count in record {record_id}.")

            for column in required:
                if not clean_text(row.get(column)):
                    raise ValueError(f"Missing {column} in record {record_id}")

            try:
                assessment_date = date.fromisoformat(
                    clean_text(row["assessment_date"])
                )
            except ValueError as error:
                raise ValueError(
                    f"Invalid assessment_date in record {record_id}: "
                    f"{row['assessment_date']!r}"
                ) from error

            key = (assessment_date, record_id)
            if key in keys:
                raise ValueError(f"Duplicate freight key: {key}.")
            keys.add(key)
            if record_id.startswith("FIQ-CAPE-"):
                raise ValueError("Use ingest_capesize.py for the Capesize research snapshot.")
            parse_flag(row.get("extreme_flag"), record_id)
            if clean_text(row.get("target_data_type")) not in ("", "synthetic"):
                raise ValueError(f"Expected a synthetic target in record {record_id}.")
            if clean_text(row.get("raw_payload")):
                parse_raw_payload(row, record_id)
            rate = parse_decimal(
                row["freight_rate_usd_per_tonne"],
                "freight_rate_usd_per_tonne",
                record_id,
            )
            if rate is None or rate <= 0:
                raise ValueError(
                    f"Freight rate must be greater than zero in record {record_id}."
                )

            payload = row_payload_if_needed(row, record_id)
            extract_country(row, "origin_country", record_id, payload)
            extract_country(row, "destination_country", record_id, payload)

            distance = optional_decimal(
                row, "route_distance_nm", payload, "route_distance_nm", record_id
            )
            if distance is not None and distance <= 0:
                raise ValueError(
                    f"route_distance_nm must be positive in record {record_id}."
                )
            optional_decimal(
                row, "bdi_proxy_value", payload, "bdi_value", record_id
            )
            optional_decimal(
                row, "bpi_proxy_value", payload, "bpi_value", record_id
            )

            if coverage_start is None or assessment_date < coverage_start:
                coverage_start = assessment_date
            if coverage_end is None or assessment_date > coverage_end:
                coverage_end = assessment_date

    if row_count == 0:
        raise ValueError("CSV file contains no data rows.")
    return keys, coverage_start, coverage_end


def get_or_create_port(cur, name, country, cache):
    key = (name, country)

    if key in cache:
        return cache[key]

    cur.execute(
        """
        INSERT INTO ports (port_name, country, coordinate_status, notes)
        VALUES (%s, %s, 'unknown', %s)
        ON CONFLICT (port_name, country) DO NOTHING
        RETURNING port_id
        """,
        (
            name,
            country,
            "Imported from synthetic data; coordinates and "
            "physical limits require source verification."
        )
    )

    result = cur.fetchone()

    if result is None:
        cur.execute(
            """
            SELECT port_id FROM ports
            WHERE port_name = %s AND country = %s
            """,
            (name, country)
        )
        result = cur.fetchone()

    if result is None:
        raise RuntimeError(f"Unable to resolve port {name!r} in {country!r}.")

    port_id = result[0]
    cache[key] = port_id

    return port_id


def get_or_create_lane(cur, row, origin_id, dest_id, source_id, cache):
    route_id = clean_text(row["route_id"])

    if route_id in cache:
        return cache[route_id]

    cur.execute(
        """
        INSERT INTO trade_lanes (
            route_id, origin_port_id, destination_port_id,
            commodity, vessel_class, feasibility_status,
            direct_fixture_evidence, source_id, notes
        )
        VALUES (%s, %s, %s, %s, %s,
                'candidate_synthetic_scenario', FALSE, %s, %s)
        ON CONFLICT (route_id) DO NOTHING
        RETURNING lane_id
        """,
        (
            route_id,
            origin_id,
            dest_id,
            clean_text(row["commodity"]),
            clean_text(row["vessel_class"]),
            source_id,
            "Candidate synthetic scenario; not proof of an executed fixture."
        )
    )

    result = cur.fetchone()

    if result is None:
        cur.execute(
            "SELECT lane_id FROM trade_lanes WHERE route_id = %s",
            (route_id,)
        )
        result = cur.fetchone()

    if result is None:
        raise RuntimeError(f"Unable to resolve trade lane {route_id!r}.")

    lane_id = result[0]
    cache[route_id] = lane_id

    return lane_id


def table_fingerprint(cur, table):
    cur.execute(
        f"""SELECT count(*), md5(string_agg(to_jsonb(t)::text,
                    chr(10) ORDER BY to_jsonb(t)::text COLLATE "C")) FROM {table} t"""
    )
    return cur.fetchone()


def validate_replacement(cur, expected, previous, protected):
    cur.execute(
        """SELECT assessment_date, record_id, source_id, lane_id, route_id,
                  origin_port, destination_port, commodity, vessel_class,
                  freight_rate_usd_per_tonne, rate_unit, route_distance_nm,
                  bdi_proxy_value, bpi_proxy_value, target_data_type,
                  index_data_type, extreme_flag, source_reference,
                  assumptions_notes, raw_payload
           FROM freight_observations"""
    )
    actual = {(row[0], row[1]): row[2:] for row in cur}
    if actual.keys() != expected.keys():
        raise ValueError("Freight keys changed during replacement.")
    for key, values in actual.items():
        if values != expected[key]:
            raise ValueError(f"Stored freight values differ from the CSV for {key}.")
        if (values[1:7], values[9:12]) != previous[key]:
            raise ValueError(f"Existing lane, route, or proxy values changed for {key}.")
    for table, fingerprint in protected.items():
        if table_fingerprint(cur, table) != fingerprint:
            raise ValueError(f"Unrelated data changed in {table}.")
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")


def main():
    parser = argparse.ArgumentParser(
        description="Import FreightIQ freight CSV into PostgreSQL."
    )
    parser.add_argument("--input", required=True, help="Input CSV path")
    parser.add_argument(
        "--replace-existing", action="store_true",
        help="Require the existing freight table to have exactly the input keys.",
    )
    parser.add_argument("--expected-baseline", help="SHA-256 of the verified backup table fingerprints")
    args = parser.parse_args()
    if args.expected_baseline and not args.replace_existing:
        parser.error("--expected-baseline requires --replace-existing")

    path = Path(args.input)

    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    keys, coverage_start, coverage_end = validate_csv(path)
    row_count = len(keys)
    calibrated = path.name == CALIBRATED_FILENAME
    source_notes = (
        "Synthetic freight data. BDI/BPI values are synthetic proxies, "
        "not historical Baltic Exchange data."
    )
    if calibrated:
        digest_csv = hashlib.sha256(path.read_bytes()).hexdigest()
        source_notes += (
            f" Calibrated CSV SHA-256: {digest_csv}. The CSV freight rate is "
            "authoritative. The embedded raw payload retains the reviewed "
            "generation evidence and its original rate."
        )

    database_url = get_database_url()

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            previous = {}
            protected = {}
            expected = {}
            if args.replace_existing:
                cur.execute("SET LOCAL lock_timeout = '15s'")
                cur.execute(
                    "LOCK TABLE " + ", ".join(REPLACEMENT_TABLES)
                    + " IN SHARE ROW EXCLUSIVE MODE"
                )
                baseline = {table: table_fingerprint(cur, table) for table in REPLACEMENT_TABLES}
                digest = hashlib.sha256(json.dumps(baseline, sort_keys=True).encode()).hexdigest()
                if args.expected_baseline and digest != args.expected_baseline:
                    raise ValueError("Live database differs from the verified backup baseline.")
                protected = {table: baseline[table] for table in PROTECTED_TABLES}
                cur.execute(
                    """SELECT assessment_date, record_id, lane_id, route_id, origin_port,
                              destination_port, commodity, vessel_class, route_distance_nm,
                              bdi_proxy_value, bpi_proxy_value FROM freight_observations"""
                )
                previous = {(row[0], row[1]): (row[2:8], row[8:]) for row in cur}
                if previous.keys() != keys:
                    raise ValueError(
                        f"Freight key mismatch: {len(keys - previous.keys())} missing "
                        f"from the database, {len(previous.keys() - keys)} extra."
                    )
                cur.execute("SELECT * FROM data_sources WHERE source_name IS DISTINCT FROM %s", (path.name,))
                prior_sources = set(cur.fetchall())
                cur.execute("SELECT * FROM ingestion_runs")
                prior_runs = set(cur.fetchall())

            cur.execute(
                """
                INSERT INTO data_sources (
                    source_name, publisher, source_url, dataset_type,
                    units, frequency, coverage_start, coverage_end,
                    provenance_notes
                )
                VALUES (%s, %s, %s, 'synthetic', 'USD/DMT',
                        'daily', %s, %s, %s)
                ON CONFLICT (source_name, dataset_type)
                DO UPDATE SET provenance_notes = EXCLUDED.provenance_notes
                RETURNING source_id
                """,
                (
                    path.name,
                    "FreightIQ team",
                    None,
                    coverage_start,
                    coverage_end,
                    source_notes
                )
            )

            source_id = cur.fetchone()[0]

            cur.execute(
                """
                INSERT INTO ingestion_runs (
                    source_id, file_name, status, rows_read, rows_attempted
                )
                VALUES (%s, %s, 'running', %s, 0)
                RETURNING ingestion_run_id
                """,
                (source_id, path.name, row_count)
            )

            run_id = cur.fetchone()[0]

        # Regular imports retain failed audit rows. A replacement is atomic.
        if not args.replace_existing:
            conn.commit()

        attempted = 0
        try:
            port_cache = {}
            lane_cache = {}

            with conn.cursor() as cur:
                with path.open(encoding="utf-8-sig", newline="") as file:
                    for row in csv.DictReader(file):
                        attempted += 1
                        record_id = clean_text(row["record_id"])
                        payload = row_payload_if_needed(row, record_id)
                        origin = clean_text(row["origin_port"])
                        destination = clean_text(row["destination_port"])
                        origin_country = extract_country(
                            row, "origin_country", record_id, payload
                        )
                        destination_country = extract_country(
                            row, "destination_country", record_id, payload
                        )
                        origin_id = get_or_create_port(
                            cur, origin, origin_country, port_cache
                        )
                        destination_id = get_or_create_port(
                            cur, destination, destination_country, port_cache
                        )
                        lane_id = get_or_create_lane(
                            cur,
                            row,
                            origin_id,
                            destination_id,
                            source_id,
                            lane_cache,
                        )

                        route_distance = optional_decimal(
                            row,
                            "route_distance_nm",
                            payload,
                            "route_distance_nm",
                            record_id,
                        )
                        if route_distance is not None and route_distance <= 0:
                            raise ValueError(
                                f"route_distance_nm must be positive in "
                                f"record {record_id}."
                            )
                        bdi_value = optional_decimal(
                            row, "bdi_proxy_value", payload, "bdi_value", record_id
                        )
                        bpi_value = optional_decimal(
                            row, "bpi_proxy_value", payload, "bpi_value", record_id
                        )
                        if calibrated:
                            row["authoritative_rate_field"] = "freight_rate_usd_per_tonne"
                            row["embedded_payload_role"] = "reviewed_generation_evidence"

                        cur.execute(
                            """
                            INSERT INTO freight_observations (
                                assessment_date, record_id, source_id, lane_id,
                                route_id, origin_port, destination_port,
                                commodity, vessel_class,
                                freight_rate_usd_per_tonne, rate_unit,
                                route_distance_nm, bdi_proxy_value,
                                bpi_proxy_value, target_data_type,
                                index_data_type, extreme_flag,
                                source_reference, assumptions_notes, raw_payload
                            )
                            VALUES (
                                %s, %s, %s, %s, %s, %s, %s, %s, %s,
                                %s, %s, %s, %s, %s, 'synthetic',
                                %s, %s, %s, %s, %s
                            )
                            ON CONFLICT (assessment_date, record_id)
                            DO UPDATE SET
                                source_id = EXCLUDED.source_id,
                                lane_id = EXCLUDED.lane_id,
                                route_id = EXCLUDED.route_id,
                                origin_port = EXCLUDED.origin_port,
                                destination_port = EXCLUDED.destination_port,
                                commodity = EXCLUDED.commodity,
                                vessel_class = EXCLUDED.vessel_class,
                                freight_rate_usd_per_tonne =
                                    EXCLUDED.freight_rate_usd_per_tonne,
                                rate_unit = EXCLUDED.rate_unit,
                                route_distance_nm = EXCLUDED.route_distance_nm,
                                bdi_proxy_value = EXCLUDED.bdi_proxy_value,
                                bpi_proxy_value = EXCLUDED.bpi_proxy_value,
                                target_data_type = EXCLUDED.target_data_type,
                                index_data_type = EXCLUDED.index_data_type,
                                extreme_flag = EXCLUDED.extreme_flag,
                                source_reference = EXCLUDED.source_reference,
                                assumptions_notes = EXCLUDED.assumptions_notes,
                                raw_payload = EXCLUDED.raw_payload,
                                imported_at = now()
                            """,
                            (
                                date.fromisoformat(
                                    clean_text(row["assessment_date"])
                                ),
                                record_id,
                                source_id,
                                lane_id,
                                clean_text(row["route_id"]),
                                origin,
                                destination,
                                clean_text(row["commodity"]),
                                clean_text(row["vessel_class"]),
                                parse_decimal(
                                    row["freight_rate_usd_per_tonne"],
                                    "freight_rate_usd_per_tonne",
                                    record_id,
                                ),
                                clean_text(row.get("rate_unit")) or None,
                                route_distance,
                                bdi_value,
                                bpi_value,
                                clean_text(row.get("index_data_type"))
                                or "synthetic_proxy_not_historical_observation",
                                parse_flag(row.get("extreme_flag"), record_id),
                                clean_text(row.get("source_reference")) or None,
                                clean_text(row.get("assumptions_notes")) or None,
                                Jsonb(row),
                            ),
                        )
                        if args.replace_existing:
                            key = (date.fromisoformat(clean_text(row["assessment_date"])), record_id)
                            expected[key] = (
                                source_id, lane_id, clean_text(row["route_id"]), origin,
                                destination, clean_text(row["commodity"]),
                                clean_text(row["vessel_class"]),
                                parse_decimal(row["freight_rate_usd_per_tonne"],
                                              "freight_rate_usd_per_tonne", record_id),
                                clean_text(row.get("rate_unit")) or None,
                                route_distance, bdi_value, bpi_value, "synthetic",
                                clean_text(row.get("index_data_type"))
                                or "synthetic_proxy_not_historical_observation",
                                parse_flag(row.get("extreme_flag"), record_id),
                                clean_text(row.get("source_reference")) or None,
                                clean_text(row.get("assumptions_notes")) or None,
                                row,
                            )

                cur.execute(
                    """
                    UPDATE ingestion_runs
                    SET status = 'success', finished_at = now()
                    WHERE ingestion_run_id = %s
                    """,
                    (run_id,)
                )
                cur.execute(
                    """
                    UPDATE ingestion_runs
                    SET rows_attempted = %s
                    WHERE ingestion_run_id = %s
                    """,
                    (attempted, run_id),
                )

                cur.execute("SELECT count(*) FROM freight_observations")
                total = cur.fetchone()[0]

                cur.execute("SELECT count(*) FROM ports")
                ports = cur.fetchone()[0]

                cur.execute("SELECT count(*) FROM trade_lanes")
                lanes = cur.fetchone()[0]

                if args.replace_existing:
                    if expected.keys() != keys or attempted != row_count:
                        raise ValueError("CSV keys changed during the replacement.")
                    if calibrated and hashlib.sha256(path.read_bytes()).hexdigest() != digest_csv:
                        raise ValueError("Calibrated CSV changed during the replacement.")
                    validate_replacement(cur, expected, previous, protected)
                    cur.execute(
                        "SELECT source_name, dataset_type, provenance_notes FROM data_sources WHERE source_id = %s",
                        (source_id,),
                    )
                    if cur.fetchone() != (path.name, "synthetic", source_notes):
                        raise ValueError("Freight source provenance did not match.")
                    cur.execute("SELECT * FROM data_sources WHERE source_name IS DISTINCT FROM %s", (path.name,))
                    if set(cur.fetchall()) != prior_sources:
                        raise ValueError("Previous data sources changed during replacement.")
                    cur.execute("SELECT * FROM ingestion_runs WHERE ingestion_run_id <> %s", (run_id,))
                    if set(cur.fetchall()) != prior_runs:
                        raise ValueError("Previous ingestion history changed during replacement.")
                    cur.execute(
                        "SELECT source_id, file_name, status, rows_read, rows_attempted FROM ingestion_runs WHERE ingestion_run_id = %s",
                        (run_id,),
                    )
                    if cur.fetchone() != (source_id, path.name, "success", row_count, row_count):
                        raise ValueError("Replacement ingestion history did not match.")
                    print(f"Pre-commit validation passed for {row_count} freight records.")

            conn.commit()

        except Exception as error:
            conn.rollback()
            if args.replace_existing:
                raise

            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE ingestion_runs
                    SET status = 'failed',
                        finished_at = now(),
                        rows_attempted = %s,
                        error_message = %s
                    WHERE ingestion_run_id = %s
                    """,
                    (attempted, str(error)[:2000], run_id)
                )

            conn.commit()
            raise

    print(f"Import completed: {row_count} rows processed.")
    print(f"Freight records: {total}, Ports: {ports}, Trade lanes: {lanes}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
