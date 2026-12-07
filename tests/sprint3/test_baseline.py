from datetime import date
from decimal import Decimal

from optimization.baseline import evaluate_b0, evaluate_b1
from optimization.schemas import CargoRequest, WeightBasis, BaselinePolicy
from tests.sprint3.deterministic_fixtures import load_vessel, load_port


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
    from optimization.schemas import HandlingMode
    from tests.sprint3.transfer_fixtures import make_lighterage_request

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

    from validation.sprint3 import baseline_comparison_demo

    monkeypatch.setattr(
        baseline_comparison_demo, "verify_milp_result",
        lambda request, result: SimpleNamespace(verified=False, mismatches=("injected disagreement",)),
    )
    with pytest.raises(SystemExit, match="injected disagreement"):
        baseline_comparison_demo.main()
