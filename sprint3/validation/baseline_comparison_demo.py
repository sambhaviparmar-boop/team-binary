"""Synthetic baseline comparison for FreightIQ, B0 and B1."""

import json
from pathlib import Path
from datetime import date
from decimal import Decimal

from sprint3.optimization.supporting_modules.baseline import evaluate_b0, evaluate_b1, compare_costs
from sprint3.optimization.cargo_request.schemas import BaselinePolicy, CargoRequest, DataClassification, DeterministicOptimizationInput, HandlingMode, ValidationMode, WeightBasis
from sprint3.optimization.optimization.solver import solve_deterministic
from sprint3.optimization.independent_verification.oracle import verify_milp_result
from sprint3.tests.deterministic_fixtures import load_vessel, load_port, prepare_one_plan, synthetic_cost_input
from sprint3.validation import write_csv_report


def main(*, report_dir: Path | None = None) -> None:
    origin = date(2026, 12, 5)
    cargo = CargoRequest("PHASE9-SYNTHETIC", 10000, "coking_coal", WeightBasis.WMT, 8.0)
    panamax = load_vessel("Panamax")
    paradigm = load_port("Paradip")
    vessels = tuple(load_vessel(name) for name in ("Supramax", "Panamax", "Capesize"))
    b0 = evaluate_b0(cargo, panamax=panamax, paradip=paradigm, spot_freight_rate=Decimal("112"), decision_origin=origin)
    b1 = evaluate_b1(cargo, vessels=vessels, port=paradigm, spot_freight_rate=Decimal("112"), decision_origin=origin)
    plans = tuple(
        prepare_one_plan(
            vessel_class=class_name,
            port_name="Paradip",
            cargo=cargo,
            cost_input=synthetic_cost_input(
                freight_rate={"Supramax": 98.0, "Panamax": 112.0, "Capesize": 84.0}[class_name]
            ),
        )
        for class_name in ("Supramax", "Panamax", "Capesize")
    )
    request = DeterministicOptimizationInput(
        cargo=cargo,
        candidate_plans=plans,
        evaluation_date=origin,
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
    solver_result = solve_deterministic(request)
    oracle = verify_milp_result(request, solver_result)
    if not oracle.verified:
        raise SystemExit(f"Baseline comparison oracle disagreement: {oracle.mismatches}")
    if solver_result.selected_plan is None:
        raise SystemExit("FreightIQ synthetic comparison has no selected plan.")
    selected = solver_result.selected_plan
    from sprint3.optimization.cargo_request.schemas import BaselineDecision
    freightiq = BaselineDecision(
        BaselinePolicy.FREIGHTIQ,
        cargo.request_id,
        origin,
        selected.vessel_class,
        selected.port_id,
        selected.berth_id,
        HandlingMode.DIRECT,
        0,
        True,
        selected.total_cost,
        None,
        "USD",
        {"total": selected.total_cost},
        True,
        selected.provenance,
        selected.classification,
    )
    absolute, percentage = compare_costs(freightiq, b0)
    output = {
        "data_classification": "synthetic historical replay assumptions",
        "cargo_request_id": cargo.request_id,
        "decision_origin": origin.isoformat(),
        "b0": {"cost": b0.expected_cost, "vessel": b0.vessel_class, "port": b0.port_id, "mode": b0.transportation_mode.value},
        "b1": {"cost": b1.expected_cost, "vessel": b1.vessel_class, "port": b1.port_id, "mode": b1.transportation_mode.value},
        "freightiq": {"cost": freightiq.expected_cost, "vessel": freightiq.vessel_class, "port": freightiq.port_id, "mode": freightiq.transportation_mode.value},
        "absolute_savings": absolute,
        "percentage_savings": percentage,
        "independent_verification": oracle.verified,
        "limitations": [
            "Synthetic rates and costs only",
            "No real-world commercial savings claim",
            "Formal B0/B1 replay remains blocked by operational data",
        ],
    }
    print(json.dumps(output, indent=2, sort_keys=True))
    reports = report_dir or Path(__file__).resolve().parents[2] / "sprint3" / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "baseline_comparison.json").write_text(json.dumps(output, indent=2))
    rows = ({"policy": policy, **output[key]}
            for policy, key in (("B0", "b0"), ("B1", "b1"), ("FreightIQ", "freightiq")))
    write_csv_report(reports / "baseline_comparison.csv", rows,
                     ("policy", "cost", "vessel", "port", "mode"))


if __name__ == "__main__":
    main()
