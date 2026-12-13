"""Point-in-time offline synthetic replay using frozen forecast origins."""

import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from sprint3.optimization.supporting_modules.baseline import evaluate_b0, evaluate_b1
from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
from sprint3.optimization.independent_verification.oracle import verify_stochastic_milp_result
from sprint3.optimization.optimization.stochastic_solver import solve_stochastic
from sprint3.tests.deterministic_fixtures import load_port, load_vessel, synthetic_cargo
from sprint3.validation import write_csv_report
from sprint3.validation.stochastic_optimization_demo import build_request


ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = ROOT / "sprint3" / "reports"


def replay_origins() -> tuple[date, ...]:
    return (date(2025, 7, 1), date(2025, 8, 1), date(2025, 9, 1))


def run_replay() -> tuple[dict, ...]:
    adapter = FrozenForecastAdapter()
    observations = adapter.observations
    series = observations.loc[
        observations["route_id"].eq("AUS-HYD-PRD")
        & observations["vessel_class"].eq("Panamax")
        & observations["commodity"].eq("coking_coal")
    ]
    observed_rates = {
        str(row.assessment_date)[:10]: Decimal(str(row.freight_rate_usd_per_tonne))
        for row in series.itertuples()
    }
    cargo = synthetic_cargo(10_000)
    panamax = load_vessel("Panamax")
    paradip = load_port("Paradip")
    vessels = tuple(load_vessel(name) for name in ("Supramax", "Panamax", "Capesize"))
    dmt = Decimal(str(cargo.quantity_tonnes)) * (1 - Decimal(str(cargo.moisture_percent)) / 100)
    rows = []
    for origin in replay_origins():
        spot = observed_rates[origin.isoformat()]
        f30, f60 = (
            adapter.predict_distribution("AUS-HYD-PRD", "Panamax", "coking_coal", origin, horizon)
            for horizon in (30, 60)
        )
        b0 = evaluate_b0(cargo, panamax=panamax, paradip=paradip, spot_freight_rate=spot, decision_origin=origin)
        b1 = evaluate_b1(cargo, vessels=vessels, port=paradip, spot_freight_rate=spot, decision_origin=origin)
        if not (b0.feasible and b1.feasible and b1.vessel_class == panamax.vessel_class):
            raise ValueError("Replay requires comparable B0/B1 direct Panamax decisions.")
        request = build_request(origin, cargo, spot, f30, f60)
        solved = solve_stochastic(request)
        oracle = verify_stochastic_milp_result(request, solved)
        if not oracle.verified or solved.selected_plan is None:
            raise ValueError(f"Replay selection could not be verified for {origin}: {oracle.mismatches}")
        # Freeze the selected offset before looking up any post-origin realized price.
        offset = solved.selected_plan.booking_option.booking_offset_days
        realized_date = origin + timedelta(days=offset)
        realized = observed_rates[realized_date.isoformat()]
        # No historical operating-cost observations: apply an identical normal,
        # zero-wait evaluation condition to all three frozen decisions.
        normal_nonfreight_usd = 15_000
        baseline_total = float(dmt * spot) + normal_nonfreight_usd
        if any(abs(decision.expected_cost - float(dmt * spot)) > 1e-6 for decision in (b0, b1)):
            raise ValueError("Baseline freight disagrees with independent USD/DMT calculation.")
        realized_total = float(dmt * realized) + normal_nonfreight_usd
        rows.append({
            "decision_origin": origin.isoformat(), "route": "AUS-HYD-PRD",
            "vessel": "Panamax", "spot_rate": float(spot),
            "forecast_30_q50": float(f30.q50), "forecast_60_q50": float(f60.q50),
            "booking_offset_days": offset, "realized_observation_date": realized_date.isoformat(),
            "future_realized_rate": float(realized), "oracle_verified": oracle.verified,
            "b0_realized_cost_usd": baseline_total, "b1_realized_cost_usd": baseline_total,
            "freightiq_expected_cost_usd": solved.objective_value,
            "freightiq_realized_cost_usd": realized_total,
            "realized_savings_usd": baseline_total - realized_total,
            "classification": "synthetic_historical_replay",
            "leakage_status": "selection_before_realized_outcome_lookup",
            "held_out_status": "previously_inspected_synthetic_2025_test_set",
        })
    return tuple(rows)


def main(*, report_dir: Path = REPORT_DIR) -> None:
    rows = run_replay()
    report_dir.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for row in rows for key in row})
    write_csv_report(report_dir / "market_replay_results.csv", rows, fields)
    (report_dir / "market_replay_results.json").write_text(json.dumps({"results": rows}, indent=2))
    print(json.dumps({"classification": "synthetic historical replay", "results": rows}, indent=2))


if __name__ == "__main__":
    main()
