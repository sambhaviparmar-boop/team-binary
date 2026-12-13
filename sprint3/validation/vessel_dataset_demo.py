"""Inspect screened vessel research data without constructing solver inputs."""

import argparse
from collections import Counter
import json
from pathlib import Path

from sprint3.optimization.reference_data.data_loader import ResearchDatasetLoader
from sprint3.optimization.supporting_modules.research_datasets import PROCESSED
from sprint3.optimization.cargo_request.schemas import ValidationMode


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=PROCESSED)
    args = parser.parse_args(argv)
    records = ResearchDatasetLoader(args.input_dir, mode=ValidationMode.DEVELOPMENT).load_vessels()
    audit = json.loads((args.input_dir / "vessel_validation.json").read_text())
    print(json.dumps({
        "classification": "unverified research only",
        "original": audit["manifest"]["record_count"],
        "relevant_bulk": audit["bulk_records"], "screened": len(records),
        "screened_with_positive_reported_dwt_dimensions_draft": audit["screened_all_positive"],
        "confirmed_physical_specifications": 0,
        "rejections": audit["rejected"], "rejection_reasons": audit["rejection_reasons"],
        "derived_classes": Counter(row["derived_vessel_class"] for row in records),
        "missing_mandatory_inputs": Counter(
            field for row in records for field in row["missing_required_fields"].split("|")
        ),
        "candidate_eligibility": Counter(row["optimization_eligibility"] for row in records),
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
