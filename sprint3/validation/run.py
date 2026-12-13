"""Run Sprint 3 checks without rewriting checked-in examples or reports."""

import argparse
from contextlib import redirect_stdout
import importlib
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import psycopg

from sprint3.optimization.supporting_modules.run_repository import ValidationEvidenceRepository

MODES = {
    "deterministic": ("deterministic_demo",),
    "transfer": ("transfer_optimization_demo",),
    "forecast": ("forecast_optimization_demo",),
    "stochastic": ("stochastic_optimization_demo",),
    "acceptance": ("run_acceptance_scenarios",),
    "baseline": ("baseline_comparison_demo",),
    "replay": ("market_replay",),
    "sensitivity": ("sensitivity_analysis",),
    "datasets": ("vessel_dataset_demo", "demurrage_dataset_demo", "port_reference_demo"),
    "explainability": ("explainable_optimization_demo",),
    "feasibility": ("feasibility_demo",),
    "closure": ("closure_transfer_cases",),
}
REPORT_WRITERS = {
    "run_acceptance_scenarios", "baseline_comparison_demo", "market_replay",
    "sensitivity_analysis", "explainable_optimization_demo", "closure_transfer_cases",
}
ARCHIVE_FILES = (
    "scenario_acceptance.json", "scenario_acceptance.csv",
    "closure_acceptance/scenario_acceptance.json", "closure_acceptance/scenario_acceptance.csv",
    "stochastic_recommendation.json", "closure_transfer_thresholds.json",
    "baseline_comparison.json", "baseline_comparison.csv",
    "market_replay_results.json", "market_replay_results.csv",
    "sensitivity_results.json", "sensitivity_results.csv",
)
DSN_ENV = "SPRINT3_EVIDENCE_DATABASE_URL"


def _run_module(name: str, report_dir: Path, args: argparse.Namespace) -> object:
    module = importlib.import_module(f".{name}", __package__)
    output = StringIO()
    with redirect_stdout(output):
        if name in REPORT_WRITERS:
            module.main(report_dir=report_dir)
        elif name in {"vessel_dataset_demo", "feasibility_demo"}:
            module.main([])
        elif name == "demurrage_dataset_demo":
            module.main(["--demurrage-id", args.demurrage_id])
        else:
            module.main()
    # The explainability demo prints two independent public contract objects.
    if name == "explainable_optimization_demo":
        return {
            kind: json.loads((report_dir / f"{kind}_recommendation.json").read_text())
            for kind in ("deterministic", "stochastic")
        }
    if name == "feasibility_demo":
        return {"report": output.getvalue()}
    return json.loads(output.getvalue())


def _text_exports(directory: Path, names: tuple[str, ...]) -> dict[str, str]:
    return {
        name: (directory / name).read_bytes().decode("utf-8")
        for name in names if (directory / name).is_file()
    }


def _write_exports(directory: Path, exports: dict[str, str]) -> None:
    for name, content in exports.items():
        path = Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"Invalid export path: {name}")
        destination = directory / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content.encode("utf-8"))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--mode", choices=(*MODES, "all"))
    action.add_argument("--archive-existing", type=Path, metavar="REPORT_DIR")
    action.add_argument("--retrieve", metavar="EVIDENCE_ID")
    parser.add_argument("--persist", action="store_true", help=f"Store results using {DSN_ENV}.")
    parser.add_argument("--export-dir", type=Path, help="Write JSON and available CSV exports here.")
    parser.add_argument("--demurrage-id", default="DEM-0000000002",
                        help="Research observation selected by the datasets demo.")
    args = parser.parse_args(argv)
    if args.retrieve and args.persist:
        parser.error("--persist applies to new results, not --retrieve.")
    needs_database = args.persist or args.archive_existing is not None or args.retrieve is not None
    dsn = os.environ.get(DSN_ENV)
    if needs_database and not dsn:
        parser.error(f"Set {DSN_ENV} to the intended evidence database.")

    if args.retrieve:
        with psycopg.connect(dsn, connect_timeout=5) as connection:
            record = ValidationEvidenceRepository(connection).retrieve(args.retrieve)
        if record is None:
            parser.error("No evidence found for that ID.")
        result, exports = record["result"], record["exports"]
    elif args.archive_existing:
        exports = _text_exports(args.archive_existing, ARCHIVE_FILES)
        if not exports:
            parser.error("No recognized generated JSON/CSV exports found in that directory.")
        result = {name: json.loads(content) for name, content in exports.items()
                  if name.endswith(".json")}
    else:
        modes = MODES if args.mode == "all" else (args.mode,)
        result = {}
        with TemporaryDirectory(prefix="freightiq-validation-") as temporary:
            report_dir = Path(temporary)
            for mode in modes:
                result[mode] = {
                    name: _run_module(name, report_dir, args) for name in MODES[mode]
                }
            names = tuple(path.name for path in sorted(report_dir.iterdir())
                          if path.suffix in {".json", ".csv"})
            exports = _text_exports(report_dir, names)
        exports[f"{args.mode}.json"] = json.dumps(result, indent=2, allow_nan=False) + "\n"

    if args.persist or args.archive_existing:
        with psycopg.connect(dsn, connect_timeout=5) as connection:
            evidence_id = ValidationEvidenceRepository(connection).store(
                args.mode or "historical_archive", result, exports
            )
        print(f"Evidence ID: {evidence_id}", file=sys.stderr)
    if args.export_dir:
        _write_exports(args.export_dir, exports)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
