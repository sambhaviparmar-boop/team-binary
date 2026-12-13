"""Baseline policy, replay, and sensitivity regression checks."""

from datetime import date
from decimal import Decimal

from sprint3.optimization.supporting_modules.baseline import compare_costs, evaluate_b0, evaluate_b1
from sprint3.optimization.cargo_request.schemas import (
    BaselineDecision,
    BaselinePolicy,
    CargoRequest,
    DataClassification,
    DataStatus,
    HandlingMode,
    Provenance,
    WeightBasis,
)
from sprint3.tests.deterministic_fixtures import load_port, load_vessel
from sprint3.validation.market_replay import replay_origins, run_replay
from sprint3.validation.sensitivity_analysis import run_sensitivity


def test_b0_fixed_panamax_paradip_and_spot_only():
    cargo = CargoRequest("b0", 10000, "coking_coal", WeightBasis.WMT, 8)
    decision = evaluate_b0(
        cargo,
        panamax=load_vessel("Panamax"),
        paradip=load_port("Paradip"),
        spot_freight_rate=Decimal("100"),
        decision_origin=date(2025, 9, 1),
    )
    assert decision.policy is BaselinePolicy.B0_NAIVE_SPOT
    assert decision.vessel_class == "Panamax"
    assert decision.port_id == "synthetic-paradip"
    assert decision.booking_offset_days == 0


def test_b0_requires_explicit_spot():
    cargo = CargoRequest("b0", 10000, "coking_coal", WeightBasis.DMT)
    try:
        evaluate_b0(
            cargo,
            panamax=load_vessel("Panamax"),
            paradip=load_port("Paradip"),
            spot_freight_rate=None,
            decision_origin=date(2025, 9, 1),
        )
    except ValueError:
        return
    raise AssertionError("B0 accepted missing spot rate")


def test_b1_selects_largest_draft_compatible_class():
    cargo = CargoRequest("b1", 10000, "coking_coal", WeightBasis.WMT, 8)
    decision = evaluate_b1(
        cargo,
        vessels=tuple(load_vessel(name) for name in ("Supramax", "Panamax", "Capesize")),
        port=load_port("Paradip"),
        spot_freight_rate=Decimal("100"),
        decision_origin=date(2025, 9, 1),
    )
    assert decision.policy is BaselinePolicy.B1_RULE_OF_THUMB
    assert decision.vessel_class == "Panamax"


def test_b1_evaluates_explicit_lighterage_fallback():
    from sprint3.optimization.cargo_request.schemas import HandlingMode
    from sprint3.tests.transfer_fixtures import make_lighterage_request

    request = make_lighterage_request()
    arguments = dict(
        vessels=(request.mother_leg.vessel,), port=request.destination_port,
        spot_freight_rate=Decimal("80"), decision_origin=request.evaluation_date,
    )
    without_transfer = evaluate_b1(request.cargo, **arguments)
    assert not without_transfer.feasible
    assert without_transfer.expected_cost is None

    with_transfer = evaluate_b1(request.cargo, **arguments, lighterage_request=request)
    assert with_transfer.feasible, with_transfer
    assert with_transfer.transportation_mode is HandlingMode.LIGHTERAGE
    assert with_transfer.expected_cost > 0


def test_baseline_demo_fails_when_oracle_disagrees(monkeypatch):
    from types import SimpleNamespace

    import pytest

    from sprint3.validation import baseline_comparison_demo

    monkeypatch.setattr(
        baseline_comparison_demo, "verify_milp_result",
        lambda request, result: SimpleNamespace(verified=False, mismatches=("injected disagreement",)),
    )
    with pytest.raises(SystemExit, match="injected disagreement"):
        baseline_comparison_demo.main()


def decision(cost):
    return BaselineDecision(
        BaselinePolicy.B0_NAIVE_SPOT,
        "cargo",
        date(2025, 9, 1),
        "Panamax",
        "Paradip",
        "berth",
        HandlingMode.DIRECT,
        0,
        True,
        cost,
        cost,
        "USD",
        {"total": cost},
        True,
        (Provenance("synthetic", DataStatus.ASSUMED),),
        DataClassification.SYNTHETIC,
    )


def test_positive_zero_negative_and_missing_savings():
    freightiq = decision(80)
    positive = compare_costs(freightiq, decision(100))
    assert positive == (20, 20)
    zero = compare_costs(freightiq, decision(80))
    assert zero == (0, 0)
    negative = compare_costs(decision(120), decision(100))
    assert negative == (-20, -20)
    assert compare_costs(freightiq, decision(0)) == (None, None)


def test_replay_is_point_in_time_and_synthetic():
    origins = replay_origins()
    assert origins == tuple(sorted(origins))
    rows = run_replay()
    assert len(rows) == 3
    assert all(row["classification"].startswith(("synthetic", "blocked")) for row in rows)


def test_sensitivity_runs_include_required_parameters():
    rows = run_sensitivity()
    ids = {row["parameter"] for row in rows}
    assert {"allowable_draft_m", "demurrage_rate_usd_per_day", "congestion_wait_days", "lighterage_charge_usd", "delivery_deadline_days", "booking_horizon_days"} <= ids
