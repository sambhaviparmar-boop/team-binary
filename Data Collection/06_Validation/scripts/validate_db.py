import argparse
import csv
import sys
from pathlib import Path

import psycopg

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[2] / "08_Code_and_Handover" / "scripts"),
)
from db_config import get_database_url  # type: ignore[reportMissingImports]

from capesize.generate_capesize_data import CANONICAL, load_config

SOURCE_NAME = "BDI BCI BPI weekly historical indices - community dataset"

checks = [
    ("freight_row_count", "SELECT count(*) FROM freight_observations"),
    ("duplicate_date_record_ids", """
        SELECT count(*) FROM (
            SELECT assessment_date, record_id FROM freight_observations
            GROUP BY assessment_date, record_id HAVING count(*) > 1
        ) x
    """),
    ("freight_scenario_count", """
        SELECT count(*) FROM (
            SELECT DISTINCT route_id, vessel_class, commodity FROM freight_observations
        ) x
    """),
    ("freight_foreign_key_orphans", """
        SELECT count(*) FROM freight_observations f
        LEFT JOIN trade_lanes l ON l.lane_id = f.lane_id
        LEFT JOIN data_sources s ON s.source_id = f.source_id
        WHERE l.lane_id IS NULL OR s.source_id IS NULL
    """),
    ("nonpositive_rates", """
        SELECT count(*) FROM freight_observations
        WHERE freight_rate_usd_per_tonne <= 0 OR freight_rate_usd_per_tonne IS NULL
    """),
    ("rows_missing_port_names", """
        SELECT count(*) FROM freight_observations
        WHERE origin_port IS NULL OR destination_port IS NULL
           OR btrim(origin_port) = '' OR btrim(destination_port) = ''
    """),
    ("required_destination_ports_present", """
        SELECT count(DISTINCT destination_port) FROM freight_observations
        WHERE destination_port IN ('Paradip', 'Visakhapatnam', 'Haldia')
    """),
    ("candidate_lanes_count", "SELECT count(*) FROM trade_lanes"),
    ("community_derived_index_rows", """
        SELECT count(*) FROM market_observations mo
        JOIN data_sources ds ON ds.source_id = mo.source_id
        WHERE ds.source_name = %s AND mo.indicator_code IN ('BDI', 'BCI', 'BPI')
          AND mo.data_type = 'derived'
    """),
    ("community_derived_index_nonpositive_values", """
        SELECT count(*) FROM market_observations mo
        JOIN data_sources ds ON ds.source_id = mo.source_id
        WHERE ds.source_name = %s AND mo.indicator_code IN ('BDI', 'BCI', 'BPI')
          AND mo.data_type = 'derived' AND mo.value <= 0
    """),
    ("approved_observed_index_rows", """
        SELECT count(*) FROM market_observations
        WHERE indicator_code IN ('BDI', 'BCI', 'BPI') AND data_type = 'observed'
    """),
]

expected_values = {
    "duplicate_date_record_ids": "0",
    "nonpositive_rates": "0",
    "rows_missing_port_names": "0",
    "required_destination_ports_present": "3",
    "community_derived_index_rows": "771",
    "community_derived_index_nonpositive_values": "0",
    "approved_observed_index_rows": (
        "Verified observed index data required"
    ),
}



# Classify each database check using its established expected values.
def get_status(name, value, expected):
    zero_checks = {
        "freight_foreign_key_orphans",
        "duplicate_date_record_ids",
        "nonpositive_rates",
        "rows_missing_port_names",
        "community_derived_index_nonpositive_values",
    }
    if name in zero_checks:
        return "passed" if value == 0 else "failed"

    if name in ("freight_row_count", "freight_scenario_count", "candidate_lanes_count"):
        return "passed" if value == int(expected[name]) else "failed"
    thresholds = {
        "required_destination_ports_present": (3, "failed"),
        "community_derived_index_rows": (771, "warning"),
    }
    if name == "approved_observed_index_rows":
        return "blocked" if value == 0 else "warning"
    if name in thresholds:
        target, mismatch = thresholds[name]
        return "passed" if value == target else mismatch
    return "warning"


# Explain provenance limitations for checks that need evidence context.
def get_evidence(name, value):
    if name.startswith("community_derived_index_"):
        return (
            "Community-derived historical indices; "
            "not independently verified as official observations."
        )

    if name == "approved_observed_index_rows":
        if value == 0:
            return "No approved observed BDI/BCI/BPI records found."
        return "Records exist; verify source provenance before approval."

    if name == "freight_row_count":
        return "Freight observations include synthetic benchmark records."

    if name == "candidate_lanes_count":
        return "Lane count does not establish direct fixture evidence."

    return None


# Run all database checks, save results, and print coverage summaries.
def main():
    parser = argparse.ArgumentParser(description="Validate Sprint 1 database coverage and provenance.")
    parser.add_argument("--expect-capesize", action="store_true", help="Validate the expanded Capesize profile.")
    parser.add_argument("--read-only", action="store_true", help="Print checks without persisting validation results.")
    args = parser.parse_args()
    with CANONICAL.open(encoding="utf-8", newline="") as handle:
        original = list(csv.DictReader(handle))
    original_scenarios = {(row["route_id"], row["vessel_class"], row["commodity"]) for row in original}
    days = len({row["assessment_date"] for row in original})
    scenarios = load_config()["scenarios"] if args.expect_capesize else []
    expected = {
        **expected_values,
        "freight_row_count": len(original) + len(scenarios) * days,
        "freight_scenario_count": len(original_scenarios) + len(scenarios),
        "candidate_lanes_count": 10 + sum(scenario["lane_id"] is None for scenario in scenarios),
        "freight_foreign_key_orphans": 0,
    }
    validation_results = []
    with psycopg.connect(get_database_url()) as conn:
        with conn.cursor() as cur:
            if args.read_only:
                cur.execute("SET TRANSACTION READ ONLY")
            # Run validation checks and prepare their results.
            for name, sql in checks:
                if name.startswith("community_derived_index_"):
                    cur.execute(sql, (SOURCE_NAME,))
                else:
                    cur.execute(sql)

                value = cur.fetchone()[0]
                status = get_status(name, value, expected)
                target = expected.get(name)
                evidence = get_evidence(name, value)

                print(f"{name}: {value} [{status.upper()}]")
                validation_results.append(
                    (
                        name,
                        status,
                        str(value),
                        str(target) if target is not None else None,
                        evidence,
                    )
                )

            if not args.read_only:
                # Persist results from this validation run.
                cur.executemany(
                    """
                    INSERT INTO validation_results (
                        check_name,
                        status,
                        observed_value,
                        expected_value,
                        evidence
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    validation_results,
                )

                print(
                    f"\nSaved {len(validation_results)} validation "
                    "results to validation_results."
                )

            # Community-derived historical index coverage.
            cur.execute(
                """
                SELECT
                    mo.indicator_code,
                    count(*) AS rows,
                    count(DISTINCT mo.observed_at) AS unique_dates,
                    min(mo.observed_at) AS first_date,
                    max(mo.observed_at) AS last_date
                FROM market_observations mo
                JOIN data_sources ds
                    ON ds.source_id = mo.source_id
                WHERE ds.source_name = %s
                  AND mo.indicator_code IN ('BDI', 'BCI', 'BPI')
                  AND mo.data_type = 'derived'
                GROUP BY mo.indicator_code
                ORDER BY mo.indicator_code
                """,
                (SOURCE_NAME,),
            )

            print("\nCommunity-derived index coverage:")
            for row in cur.fetchall():
                print(
                    f"  {row[0]}: rows={row[1]}, "
                    f"unique_dates={row[2]}, "
                    f"first={row[3]}, last={row[4]}"
                )

            # Freight rows by destination port.
            cur.execute(
                """
                SELECT destination_port, count(*)
                FROM freight_observations
                GROUP BY destination_port
                ORDER BY destination_port
                """
            )

            print("\nRows by destination:")
            for row in cur.fetchall():
                print(f"  {row[0]}: {row[1]}")

            # Freight dataset date coverage.
            cur.execute(
                """
                SELECT
                    min(assessment_date),
                    max(assessment_date),
                    count(DISTINCT assessment_date)
                FROM freight_observations
                """
            )

            print("\nFreight date coverage:", cur.fetchone())

    if any(result[1] == "failed" for result in validation_results):
        sys.exit(1)


if __name__ == "__main__":
    main()
