from validation.sprint3.sensitivity_analysis import run_sensitivity


def test_sensitivity_runs_include_required_parameters():
    rows = run_sensitivity()
    ids = {row["parameter"] for row in rows}
    assert {"allowable_draft_m", "demurrage_rate_usd_per_day", "congestion_wait_days", "lighterage_charge_usd", "delivery_deadline_days", "booking_horizon_days"} <= ids
