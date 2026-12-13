"""Inspect published port references without promoting them into solver inputs."""
import csv
import json

from sprint3.optimization.reference_data.data_loader import ResearchDatasetLoader
from sprint3.optimization.supporting_modules.research_datasets import PROCESSED
from sprint3.optimization.cargo_request.schemas import ValidationMode


def main():
    loader = ResearchDatasetLoader(PROCESSED, mode=ValidationMode.DEVELOPMENT)
    references = loader.load_lighterage_references()
    with (PROCESSED / "dhamra_port_reference.csv").open(newline="", encoding="utf-8") as stream:
        berths = tuple(csv.DictReader(stream, strict=True))
    if any(row["data_classification"] != "research_only" or not row["source_url"] for row in berths):
        raise ValueError("Dhamra references must be identified as research with source URLs.")
    print(json.dumps({
        "lighterage_published_components": references, "dhamra_published_design_berths": berths,
        "operationally_eligible": False, "s2": "BLOCKED",
    }, indent=2))


if __name__ == "__main__":
    main()
