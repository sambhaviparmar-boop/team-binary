"""Synthetic-only physical feasibility demonstration; no forecasts or costs."""

import argparse
from datetime import date, datetime, time
from pathlib import Path

from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.optimization.reference_data.data_loader import TomlReferenceDataLoader
from sprint3.optimization.cargo_request.schemas import (
    CargoRequest,
    FeasibilityStatus,
    ValidationMode,
    WeightBasis,
)
from sprint3.optimization.physical_feasibility.vessel_intake import maximum_cargo_intake


FIXTURE_DIR = Path(__file__).resolve().parents[2] / "sprint3" / "tests" / "fixtures"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate synthetic Sprint 3 vessel/port physical feasibility."
    )
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 5))
    args = parser.parse_args(argv)

    snapshot = TomlReferenceDataLoader(
        FIXTURE_DIR,
        mode=ValidationMode.DEVELOPMENT,
    ).load_snapshot(as_of=datetime.combine(args.as_of, time()))
    vessels = snapshot["vessels"]
    ports = snapshot["ports"]
    tide_windows = snapshot["tide_windows"]
    cargo = CargoRequest(
        request_id="synthetic-demo-cargo",
        quantity_tonnes=40000,
        commodity="coking_coal",
        weight_basis=WeightBasis.WMT,
        moisture_percent=8.0,
    )
    results = evaluate_candidate_feasibility(
        cargo,
        vessels,
        ports,
        evaluation_date=args.as_of,
        validation_mode=ValidationMode.DEVELOPMENT,
        tide_windows=tide_windows,
    )

    print("SYNTHETIC DEVELOPMENT EVIDENCE — NOT OPERATIONAL DATA")
    print(
        f"Cargo: {cargo.quantity_tonnes:,.0f} {cargo.weight_basis.value} "
        f"{cargo.commodity}; moisture={cargo.moisture_percent}%"
    )
    print("No freight forecast, cost calculation, transfer selection or optimization is performed.")

    by_id = {vessel.vessel_id: vessel for vessel in vessels}
    print("\nEligible direct combinations:")
    eligible = [result for result in results if result.status is FeasibilityStatus.FEASIBLE]
    if not eligible:
        print("  None")
    for result in eligible:
        vessel = by_id[result.vessel_id]
        port = next(item for item in ports if item.port_id == result.port_id)
        allowed_draft = port.max_draft_m
        if result.tide_window_id:
            window = next(item for item in tide_windows if item.window_id == result.tide_window_id)
            allowed_draft = (
                window.allowable_draft_m
                if allowed_draft is None
                else min(allowed_draft, window.allowable_draft_m)
            )
        intake = (
            maximum_cargo_intake(vessel, allowed_draft)
            if allowed_draft is not None
            else None
        )
        max_intake = (
            f"{intake.maximum_cargo_tonnes:,.0f} WMT"
            if intake is not None and intake.physically_feasible
            else "unavailable"
        )
        print(
            f"  {vessel.vessel_class} / {port.port_name} / {result.berth_id}: "
            f"max permissible intake {max_intake}"
        )

    print("\nRejected or blocked combinations:")
    rejected = [result for result in results if result.status is not FeasibilityStatus.FEASIBLE]
    for result in rejected:
        reasons = "; ".join(result.rejection_reasons) or "No eligible result."
        print(
            f"  {by_id[result.vessel_id].vessel_class} / {result.port_id} "
            f"/ {result.berth_id or 'berth missing'}: {result.status.value}: {reasons}"
        )


if __name__ == "__main__":
    main()
