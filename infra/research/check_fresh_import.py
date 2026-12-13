"""Print a reviewed fresh-import fingerprint, never an archival restore fingerprint."""
import sys

import pandas as pd
import psycopg

from FreightForcasting.freight_data import (
    CANONICAL_SOURCE, FREIGHT_QUERY, SCRIPTS, _database_url, _prepare_frame,
    load_research_observations,
)


def main():
    sys.path.insert(0, str(SCRIPTS))
    from ingest_capesize import original_fingerprint

    reference = load_research_observations()
    reference = reference[reference.vessel_class != "Capesize"].reset_index(drop=True)
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        cursor.execute("SELECT current_database(), count(*) FROM freight_observations")
        if cursor.fetchone() != ("freightiq", 14608):
            raise ValueError("Expected only a fresh 14,608-row calibrated load in freightiq.")
        cursor.execute(FREIGHT_QUERY, ([CANONICAL_SOURCE], "synthetic"))
        actual = _prepare_frame(cursor.fetchall())
        # Surrogate IDs and import time are assigned by each new database.
        fields = actual.columns.drop(["lane_id", "source_id", "imported_at"])
        pd.testing.assert_frame_equal(actual[fields], reference[fields], check_exact=True, check_dtype=False)
        count, fingerprint = original_fingerprint(cursor, CANONICAL_SOURCE)
        if count != len(reference):
            raise ValueError("Unexpected original row count.")
        print(fingerprint)


if __name__ == "__main__":
    main()
