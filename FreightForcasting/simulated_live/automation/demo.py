"""Reproduce December research examples in two temporary ledgers."""

import argparse
from datetime import date
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import pandas as pd

from ..forecast_contract import FORECAST_COLUMNS, RESEARCH_ONLY, require_operational_approval
from ..generate_extension import CSV_NAME, csv_bytes, json_bytes, read_observations
from ..provider import DAY, HERE, days_between, file_sha, read_json
from .config import FROZEN_END
from .observations import ObservationLedger
from .pipeline import pipeline_status, run_daily
from .storage import FORECAST_FILES


DEMO_OUTPUT = HERE.parent / "data" / "simulated_live" / "phase_4b" / "demo"


def run_demo(output):
    if output.exists():
        raise FileExistsError("Use a new directory for the demonstration artifacts.")
    first = FROZEN_END + DAY
    last = date(2026, 12, 9)
    expected_targets = {"2026-12-06": ["2027-01-05", "2027-02-04"], "2026-12-07": ["2027-01-06", "2027-02-05"],
                        "2026-12-08": ["2027-01-07", "2027-02-06"], "2026-12-09": ["2027-01-08", "2027-02-07"]}
    with TemporaryDirectory(prefix="freightiq-rolling-v2-") as temp:
        sequential = Path(temp) / "sequential"
        missed = Path(temp) / "missed"
        sequential_runs = [run_daily(sequential, as_of=day) for day in days_between(first, last)]
        run_daily(missed, as_of=first)
        catch_up = run_daily(missed, as_of=last)
        manifest_paths = list((missed / "manifests/forecasts").glob("*.json"))
        published = [*manifest_paths, *(p for p in (missed / "forecasts").glob("*/*") if p.is_file())]
        original_hashes = {path: file_sha(path) for path in published}
        repeated = run_daily(missed, as_of=last)
        assert original_hashes == {path: file_sha(path) for path in published}
        assert catch_up["generated_observations"] == 36 and catch_up["forecast_rows"] == 72
        assert repeated["generated_observations"] == repeated["forecast_rows"] == 0
        assert [event["execution_kind"] for event in catch_up["forecasts"]] == [
            "RETROSPECTIVE_CATCH_UP", "RETROSPECTIVE_CATCH_UP", "SIMULATED_DAILY"]

        ledger = ObservationLedger(sequential)
        revision = ledger.current()
        missed_ledger = ObservationLedger(missed)
        assert revision["hashes"] == missed_ledger.current()["hashes"]
        extension = read_observations(ledger.directory(revision) / CSV_NAME)
        additional = [row for row in extension if row["assessment_date"] > FROZEN_END.isoformat()]
        assert len(additional) == len({row["record_id"] for row in additional}) == 36
        assert len({(r["assessment_date"], r["route_id"], r["vessel_class"], r["commodity"]) for r in additional}) == 36

        batches = {}
        for origin in days_between(first, last):
            batch = read_json(sequential / "forecasts" / origin.isoformat() / "forecasts.json")
            other = read_json(missed / "forecasts" / origin.isoformat() / "forecasts.json")
            frame = pd.DataFrame(batch).loc[:, list(FORECAST_COLUMNS)]
            replay = pd.DataFrame(other).loc[:, list(FORECAST_COLUMNS)]
            pd.testing.assert_frame_equal(frame.drop(columns="generated_at_utc"), replay.drop(columns="generated_at_utc"))
            targets = sorted(frame["target_date"].unique())
            assert len(batch) == 24 and targets == expected_targets[origin.isoformat()]
            assert frame["forecast_status"].eq(RESEARCH_ONLY).all()
            try:
                require_operational_approval(frame)
            except ValueError as error:
                assert "no operational approval" in str(error)
            else:
                raise AssertionError("The operational admission gate accepted a research batch.")
            start = origin - 30 * DAY
            cutoff = origin - DAY
            observed = [row for row in extension if start.isoformat() <= row["assessment_date"] <= cutoff.isoformat()]
            assert len(observed) == 360 and len({row["assessment_date"] for row in observed}) == 30
            batches[origin.isoformat()] = {"rows": len(batch), "targets": targets, "input_rows": len(observed),
                                           "window": [start.isoformat(), cutoff.isoformat()],
                                           "quantiles": int(frame[["q10", "q50", "q90"]].notna().sum().sum())}
        assert sequential_runs[0]["generated_observations"] == 0 and sequential_runs[0]["forecast_rows"] == 24
        assert sum(r["generated_observations"] for r in sequential_runs[1:]) == 36
        assert sum(r["forecast_rows"] for r in sequential_runs[1:]) == 72
        assert sum(batch["quantiles"] for origin, batch in batches.items() if origin != first.isoformat()) == 216

        output.mkdir(parents=True)
        (output / "observations_2026-12-06_to_08.csv").write_bytes(csv_bytes(additional))
        (output / "forecasts").mkdir()
        for origin in batches:
            for name in FORECAST_FILES:
                suffix = Path(name).suffix
                copyfile(sequential / "forecasts" / origin / name, output / "forecasts" / f"{origin}{suffix}")
        result = {"sequential": sequential_runs, "missed_execution": catch_up, "identical_rerun": repeated,
                  "forecast_batches": batches, "status": pipeline_status(missed), "additional_observations": 36,
                  "additional_forecasts": 72, "additional_quantiles": 216,
                  "operational_admission_rejected": True, "exact_trajectory_and_replay_verified": True}
        (output / "demo_results.json").write_bytes(json_bytes(result))
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEMO_OUTPUT)
    args = parser.parse_args()
    result = run_demo(args.output_dir)
    print(f"{result['additional_observations']} new observations, {result['additional_forecasts']} new forecasts, "
          f"{result['additional_quantiles']} new quantiles. Catch-up and no-op replay verified.")


if __name__ == "__main__":
    main()
