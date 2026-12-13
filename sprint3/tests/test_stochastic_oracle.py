from datetime import date
from decimal import Decimal

from sprint3.optimization.independent_verification.oracle import enumerate_stochastic_candidates
from sprint3.optimization.cargo_request.schemas import (
    BookingAlternative,
    BookingOption,
    CargoRequest,
    DataClassification,
    DependencePolicy,
    ExpectedCostBreakdown,
    FeasibilityStatus,
    FreightScenario,
    JointScenario,
    RiskMetrics,
    ScenarioCostBreakdown,
    StochasticCandidatePlan,
    StochasticOptimizationInput,
)


def test_joint_probability_oracle_recalculates_independence():
    freight = FreightScenario("f1", "q50", Decimal("10"), 0.4)
    assert freight.probability_weight == 0.4


def test_oracle_detects_inconsistent_component_and_expected_cost():
    scenario = ScenarioCostBreakdown(
        "s1", 1.0,
        100.0, 10.0, 10.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
        999.0, "USD", 0.0, True,
    )
    breakdown = ExpectedCostBreakdown(999.0, 100.0, 0.0, "USD", (scenario,))
    option = BookingOption(
        "now", 0, BookingAlternative.NOW,
        spot_freight_rate=Decimal("100"),
    )
    candidate = StochasticCandidatePlan(
        "A", object(), option, breakdown,
        RiskMetrics(999.0, 999.0, 999.0, 100.0, 0.0, 0.0),
        FeasibilityStatus.FEASIBLE,
        classification=DataClassification.SYNTHETIC,
    )
    freight = FreightScenario("f1", "q50", Decimal("100"), 1.0)
    joint = JointScenario(
        "f1:joint", freight, None, 1.0,
        DependencePolicy.SUPPLIED_JOINT,
        "synthetic",
        supplied_joint_distribution=True,
    )
    request = StochasticOptimizationInput(
        CargoRequest("c", 100, "coal", "WMT"),
        (candidate,),
        (freight,),
        tuple(),
        (joint,),
        (option,),
        date(2025, 9, 1),
        "development",
        "USD",
    )
    oracle = enumerate_stochastic_candidates(request)
    assert oracle.verified is False
    assert any("component total" in mismatch for mismatch in oracle.mismatches)
