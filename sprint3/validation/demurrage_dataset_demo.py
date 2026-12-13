"""Estimate a synthetic claim using one explicitly selected research observation."""

import argparse
import json
from pathlib import Path

from sprint3.optimization.cost_and_uncertainty.cost_calculator import calculate_scenario_demurrage
from sprint3.optimization.reference_data.data_loader import ResearchDatasetLoader
from sprint3.optimization.supporting_modules.research_datasets import PROCESSED
from sprint3.optimization.cargo_request.schemas import ValidationMode


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=PROCESSED)
    parser.add_argument("--demurrage-id", required=True)
    args = parser.parse_args(argv)
    records = ResearchDatasetLoader(args.input_dir, mode=ValidationMode.DEVELOPMENT).load_demurrage_rates()
    selected = next((row for row in records if row["demurrage_id"] == args.demurrage_id), None)
    if selected is None:
        parser.error("Select a demurrage ID with a positive observed duration and a derived rate.")
    audit = json.loads((args.input_dir / "demurrage_validation.json").read_text())
    rate = float(selected["implied_demurrage_usd_per_day"])
    days, cost = calculate_scenario_demurrage(3.5, 2.0, rate)
    print(json.dumps({
        "classification": "unverified research only; not a contract rate",
        "original": audit["manifest"]["record_count"],
        "positive_hours": audit["positive_hours"], "zero_hours": audit["zero_hours"],
        "rates_by_charter": audit["summaries"], "outlier_fences": audit["outlier_fences_usd_per_day"],
        "research_record": selected,
        "synthetic_assumptions": {"counted_days": 3.5, "allowed_laytime_days": 2.0},
        "illustrative_demurrage_days": days, "illustrative_cost_usd": cost,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
