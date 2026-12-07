from datetime import date
from optimization.baseline import compare_costs
from optimization.schemas import BaselineDecision, BaselinePolicy, DataClassification, HandlingMode, Provenance, DataStatus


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
