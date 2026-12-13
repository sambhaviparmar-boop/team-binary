"""Oracle-checked one-at-a-time sensitivity over bounded synthetic fixtures."""

from datetime import date
from decimal import Decimal
from functools import partial
import json
from pathlib import Path

from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
from sprint3.optimization.independent_verification.oracle import verify_milp_result, verify_stochastic_milp_result, verify_transportation_result
from sprint3.optimization.optimization.solver import solve_deterministic, solve_transportation_candidates
from sprint3.optimization.optimization.stochastic_solver import solve_stochastic
from sprint3.tests.deterministic_fixtures import (
    optimization_input, prepare_one_plan, synthetic_cargo, synthetic_cost_input,
)
from sprint3.tests.transfer_fixtures import (
    direct_plan, lighterage_plan, lighterage_service, rate,
    transportation_request, transshipment_plan, transshipment_service,
)
from sprint3.validation import write_csv_report
from sprint3.validation.stochastic_optimization_demo import build_request

REPORT_DIR = Path(__file__).resolve().parents[2] / "sprint3" / "reports"


def run_sensitivity() -> tuple[dict, ...]:
    rows = []

    def sweep(parameter, base, value, solve, unit):
        baseline, changed = solve(base), solve(value)
        rows.append({
            "parameter": parameter, "original_value": base, "modified_value": value, "unit": unit,
            "baseline_candidate": baseline[0], "selected_candidate": changed[0],
            "baseline_cost_usd": baseline[1], "expected_total_cost": changed[1],
            "cost_difference": None if changed[1] is None or baseline[1] is None else changed[1] - baseline[1],
            "optimal_decision_changed": baseline[0] != changed[0],
            "solver_status": changed[2], "oracle_verified": True,
            "classification": "synthetic; demurrage stress magnitude research-only",
        })

    def direct(parameter, value):
        inputs = {"freight_rate": 100, "handling_rate": 2, "quantity": 10_000, "moisture": 10}
        inputs[parameter] = value
        cargo = synthetic_cargo(inputs["quantity"], moisture=inputs["moisture"])
        plans = tuple(prepare_one_plan(
            vessel_class=name, cargo=cargo,
            cost_input=synthetic_cost_input(freight_rate=freight, handling_rate=inputs["handling_rate"]),
        ) for name, freight in (("Panamax", inputs["freight_rate"]), ("Supramax", 104)))
        request = optimization_input(*plans)
        result = solve_deterministic(request)
        verified = verify_milp_result(request, result)
        if not verified.verified:
            raise ValueError(f"Direct sensitivity oracle mismatch: {verified.mismatches}")
        return result.selected_plan.candidate_id if result.selected_plan else None, result.objective_value, result.status.value

    for parameter, base, changed, unit in (
        ("freight_rate", 100, 110, "USD/DMT"), ("quantity", 10_000, 55_000, "WMT"),
        ("moisture", 10, 15, "%"), ("handling_rate", 2, 4, "USD/DMT"),
    ):
        sweep(parameter, base, changed, partial(direct, parameter), unit)

    def transfer(parameter, value):
        lighter_service = lighterage_service(
            throughput=value if parameter == "transfer_throughput" else 10_000,
            cost_parameters=(rate("lighterage", value if parameter == "lighterage_charge_usd" else 3, "USD/WMT"),),
        )
        lighter = lighterage_plan(
            service=lighter_service, allowable_draft_m=value if parameter == "allowable_draft_m" else 7.8,
        )
        trans_service = transshipment_service(cost_parameters=(
            rate("transshipment", value if parameter == "transshipment_cost" else 3, "USD/WMT"),
            rate("storage", 10, "USD/day"),
        ))
        request = transportation_request(direct_plan(), lighter, transshipment_plan(service=trans_service))
        result = solve_transportation_candidates(request)
        verified = verify_transportation_result(request, result)
        if not verified.verified:
            raise ValueError(f"Transfer sensitivity oracle mismatch: {verified.mismatches}")
        return result.selected_plan.candidate_id if result.selected_plan else None, result.objective_value, result.status.value

    for parameter, base, changed, unit in (
        ("allowable_draft_m", 7.8, 7.7, "m"), ("lighterage_charge_usd", 3, 6, "USD/WMT"),
        ("transfer_throughput", 10_000, 15_000, "WMT/day"), ("transshipment_cost", 3, 1, "USD/WMT"),
    ):
        sweep(parameter, base, changed, partial(transfer, parameter), unit)

    assessment = date(2025, 9, 1)
    adapter = FrozenForecastAdapter()
    f30, f60 = (
        adapter.predict_distribution("AUS-HYD-PRD", "Panamax", "coking_coal", assessment, horizon)
        for horizon in (30, 60)
    )
    cargo = synthetic_cargo()
    research = json.loads((REPORT_DIR / "DATASET_VALIDATION_RESULTS.json").read_text())
    stress_rate = round(research["demurrage"]["summaries"][0]["p95"], 2)

    def stochastic(parameter, value):
        overrides = {"laytime_days": 5.0}
        if parameter == "booking_offsets":
            value = tuple(offset for offset in (0, 30, 60) if offset <= value)
        overrides[parameter] = value
        request = build_request(assessment, cargo, Decimal("52.00"), f30, f60, **overrides)
        result = solve_stochastic(request)
        verified = verify_stochastic_milp_result(request, result)
        if not verified.verified:
            raise ValueError(f"Stochastic sensitivity oracle mismatch: {verified.mismatches}")
        return result.selected_plan.candidate_id if result.selected_plan else None, result.objective_value, result.status.value

    for name, parameter, base, changed, unit in (
        ("congestion_wait_days", "severe_wait", 6, 9, "days"),
        ("congestion_probability", "severe_probability", 0.10, 0.25, "probability"),
        ("demurrage_rate_usd_per_day", "demurrage_rate", 1000, stress_rate, "USD/day"),
        ("allowed_laytime", "laytime_days", 5, 3, "days"),
        ("delivery_deadline_days", "delivery_days", 75, 25, "days"),
        ("booking_horizon_days", "booking_offsets", 60, 30, "days"),
    ):
        sweep(name, base, changed, partial(stochastic, parameter), unit)

    return tuple(rows)


def render_chart(rows, *, report_dir: Path = REPORT_DIR):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    comparable = [row for row in rows if row["cost_difference"] is not None and row["baseline_cost_usd"]]
    labels = [row["parameter"].replace("_", " ") for row in comparable]
    changes = [100 * row["cost_difference"] / row["baseline_cost_usd"] for row in comparable]
    colors = ["#b35337" if row["optimal_decision_changed"] else "#2d6982" for row in comparable]
    figure, axis = plt.subplots(figsize=(10, 7), layout="constrained")
    bars = axis.barh(labels, changes, color=colors)
    axis.bar_label(bars, labels=[f"{value:+.1f}%" for value in changes], padding=4)
    axis.axvline(0, color="#303744", linewidth=0.8)
    axis.margins(x=0.10)
    axis.invert_yaxis()
    axis.set(title="Change in selected cost under each synthetic stress",
             xlabel="Change vs each case's baseline (%)")
    axis.grid(axis="x", alpha=0.20)
    axis.set_axisbelow(True)
    figure.savefig(report_dir / "sensitivity_cost_changes.png", dpi=160)
    plt.close(figure)


def main(*, report_dir: Path = REPORT_DIR) -> None:
    rows = run_sensitivity()
    report_dir.mkdir(parents=True, exist_ok=True)
    write_csv_report(report_dir / "sensitivity_results.csv", rows, list(rows[0]))
    (report_dir / "sensitivity_results.json").write_text(json.dumps({"results": rows}, indent=2))
    render_chart(rows, report_dir=report_dir)
    print(json.dumps({"classification": "synthetic sensitivity results", "results": rows}, indent=2))


if __name__ == "__main__":
    main()
