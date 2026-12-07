"""Run Phase 8 synthetic S1-S10 fixture checks and emit acceptance reports."""

import csv
import json
import subprocess
import time
import hashlib
from pathlib import Path
import tomllib


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "sprint3" / "fixtures" / "acceptance" / "phase8_s1_s10.toml"
REPORT_DIR = ROOT / "reports" / "sprint3" / "closure_acceptance"

TEST_NAMES = {
    "S1": "test_s1_wait_vs_lighterage_synthetic_reference_is_lighterage",
    "S2": "test_s2_remains_blocked_for_missing_dhamra_and_forecast",
    "S3": "test_s3_mechanized_berth_accepts_coking_coal_and_manual_rejects_it",
    "S4": "test_s4_oversized_visakhapatnam_vessel_is_rejected",
    "S5": "test_s5_congestion_demurrage_is_weighted_in_expected_cost",
    "S6": "test_s6_wait_forecast_decision_is_supported_by_explicit_horizons",
    "S7": "test_s7_future_booking_after_tight_laycan_is_rejected",
    "S8": "test_s8_supramax_is_expected_smallest_cost_class",
    "S9": "test_s9_three_day_closure_increases_expected_cost",
    "S10": "test_s10_no_candidate_satisfies_all_constraints_returns_infeasible",
}

EXECUTION_DEPTH = {
    "S1": ("precomputed stochastic costs; SCIP and oracle", True),
    "S2": ("direct Capesize rejection only; no complete candidate set", None),
    "S3": ("actual berth/cargo feasibility only", None),
    "S4": ("physical feasibility, deterministic cost, SCIP and oracle", True),
    "S5": ("precomputed stochastic costs; SCIP and oracle", True),
    "S6": ("frozen forecasts and booking-option validation only", None),
    "S7": ("frozen forecast and laycan schedule rejection only", None),
    "S8": ("physical feasibility, cost and SCIP/oracle; not charter deadfreight", True),
    "S9": ("precomputed disruption costs; SCIP and oracle", True),
    "S10": ("physical infeasibility, solver and oracle; no joint laycan case", True),
}


def main() -> None:
    payload = tomllib.loads(FIXTURE.read_text())
    fixture_checksum = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    records = []
    for fixture in payload["records"]:
        scenario_id = fixture["scenario_id"]
        started = time.monotonic()
        test_name = TEST_NAMES[scenario_id]
        status = "BLOCKED"
        if fixture["status"] in {"synthetic_representable", "blocked"}:
            completed = subprocess.run(
                [
                    str(ROOT / ".venv" / "bin" / "python"),
                    "-m",
                    "pytest",
                    "-q",
                    f"tests/sprint3/test_acceptance_scenarios.py::{test_name}",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            if completed.returncode:
                status = "FAIL"
            elif fixture["status"] == "synthetic_representable":
                status = "PASS"
        depth, oracle = EXECUTION_DEPTH[scenario_id]
        if status == "FAIL":
            print(completed.stdout)
            print(completed.stderr)
        records.append({
            "scenario_id": scenario_id,
            "objective": fixture["objective"],
            "fixture_version": payload["fixture_version"],
            "fixture_checksum_sha256": fixture_checksum,
            "data_classification": "synthetic",
            "expected_outcome": fixture["expected_outcome"],
            "execution_depth": depth,
            "oracle_agreement": oracle if status == "PASS" else None,
            "execution_duration_seconds": round(time.monotonic() - started, 6),
            "status": status,
            "synthetic_acceptance": status,
            "formal_operational_acceptance": "NOT RUN",
            "remaining_limitations": (
                "Original operational values, tariffs and provenance are missing."
                if fixture["status"] == "synthetic_representable"
                else "Missing Dhamra/transshipment data and supported forecasts."
            ),
        })

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "scenario_acceptance.json").write_text(
        json.dumps({"fixture_checksum_sha256": fixture_checksum, "scenarios": records}, indent=2)
    )
    fieldnames = list(records[0])
    with (REPORT_DIR / "scenario_acceptance.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    counts = {
        status: sum(record["status"] == status for record in records)
        for status in ("PASS", "FAIL", "BLOCKED", "NOT RUN")
    }
    lines = [
        "# Synthetic S1-S10 Acceptance Report",
        "",
        f"- Fixture checksum: `{fixture_checksum}`",
        f"- PASS: {counts['PASS']}",
        f"- FAIL: {counts['FAIL']}",
        f"- BLOCKED: {counts['BLOCKED']}",
        f"- NOT RUN: {counts['NOT RUN']}",
        "",
        "| Scenario | Status | Expected outcome | Formal operational acceptance |",
        "|---|---|---|---|",
    ]
    for record in records:
        lines.append(
            f"| {record['scenario_id']} | {record['status']} | {record['expected_outcome']} | NOT RUN |"
        )
    (REPORT_DIR / "SCENARIO_ACCEPTANCE_REPORT.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"counts": counts, "scenarios": records}, indent=2))
    if counts["FAIL"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
