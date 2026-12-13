"""Emit repeat-safe psql input for the proposed disposable research staging schema."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sprint3.optimization.supporting_modules.research_datasets import PROCESSED, RAW


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=RAW)
    parser.add_argument("--manifest-dir", type=Path, default=PROCESSED)
    args = parser.parse_args()

    snapshots = []
    for dataset in ("vessel", "demurrage"):
        manifest = json.loads((args.manifest_dir / f"{dataset}_validation.json").read_text())["manifest"]
        filename = "vessels.csv" if dataset == "vessel" else "demurrage_costs.csv"
        path = args.input_dir / filename
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        if manifest["original_filename"] != filename or manifest["sha256"] != checksum:
            parser.error(f"{path} does not match its validation manifest")
        with path.open(newline="", encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream, strict=True))
        if len(rows) != manifest["record_count"]:
            parser.error(f"{path} does not match its manifest row count")
        snapshots.append((filename, checksum, manifest, rows))

    writer = csv.writer(sys.stdout, lineterminator="\n")
    print(r"\set ON_ERROR_STOP on")
    print("BEGIN;")
    print("CREATE TEMP TABLE incoming_snapshots (LIKE sprint3_research.source_snapshots) ON COMMIT DROP;")
    print("CREATE TEMP TABLE incoming_observations (LIKE sprint3_research.raw_observations) ON COMMIT DROP;")
    print(r"\copy incoming_snapshots (sha256, filename, manifest) FROM STDIN WITH (FORMAT csv)")
    for filename, checksum, manifest, _ in snapshots:
        writer.writerow((checksum, filename, json.dumps(manifest, sort_keys=True)))
    print(r"\.")
    print(r"\copy incoming_observations (snapshot_sha256, source_row, payload) FROM STDIN WITH (FORMAT csv)")
    for _, checksum, _, rows in snapshots:
        for index, row in enumerate(rows, 1):
            writer.writerow((checksum, index, json.dumps(row, sort_keys=True)))
    print(r"\.")
    print("INSERT INTO sprint3_research.source_snapshots SELECT * FROM incoming_snapshots ON CONFLICT DO NOTHING;")
    print("INSERT INTO sprint3_research.raw_observations SELECT * FROM incoming_observations ON CONFLICT DO NOTHING;")
    print("""
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM incoming_observations i
        JOIN sprint3_research.raw_observations r USING (snapshot_sha256, source_row)
        WHERE r.payload IS DISTINCT FROM i.payload
    ) THEN
        RAISE EXCEPTION 'Stored observation differs from the source snapshot';
    END IF;
END $$;
""")
    print("COMMIT;")


if __name__ == "__main__":
    main()
