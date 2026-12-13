from datetime import date
from decimal import Decimal
import random

from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter

from sprint3.optimization.cargo_request.schemas import (
    CargoRequest,
    DataClassification,
    FeasibilityStatus,
    StochasticCandidatePlan,
    StochasticOptimizationInput,
    BookingAlternative,
    BookingOption,
    ExpectedCostBreakdown,
    RiskMetrics,
    FreightScenario,
    JointScenario,
    DependencePolicy,
)
from sprint3.optimization.optimization.stochastic_solver import (
    generate_bounded_booking_candidate_ids,
    solve_stochastic,
)
from sprint3.optimization.independent_verification.oracle import verify_stochastic_milp_result


def test_stochastic_solver_ties_and_nonanticipativity():
    cargo = CargoRequest("c1", 1000, "coal", "WMT")
    candidates = []
    for candidate_id, cost in (("A", 100.0), ("B", 100.0), ("C", 110.0)):
        from sprint3.optimization.cargo_request.schemas import ScenarioCostBreakdown
        breakdown = ExpectedCostBreakdown(
            cost, cost, 0.0, "USD",
            (
                ScenarioCostBreakdown(
                    "s1", 1.0, cost, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                    cost, "USD", 0, True,
                ),
            ),
        )
        option = BookingOption(
            candidate_id, 0, BookingAlternative.NOW,
            spot_freight_rate=__import__("decimal").Decimal("100"),
        )
        candidates.append(
            StochasticCandidatePlan(
                candidate_id, object(), option, breakdown,
                RiskMetrics(cost, cost, cost, cost, 0, 0),
                FeasibilityStatus.FEASIBLE,
                classification=DataClassification.SYNTHETIC,
            )
        )
    freight = FreightScenario(
        "q50", "q50", Decimal("100"), 1.0,
        currency="USD", rate_unit="USD/DMT",
    )
    request = StochasticOptimizationInput(
        cargo=cargo,
        candidate_plans=tuple(candidates),
        freight_scenarios=(freight,),
        congestion_scenarios=tuple(),
        joint_scenarios=(
            JointScenario(
                "q50:joint", freight, None, 1.0,
                DependencePolicy.SUPPLIED_JOINT,
                "synthetic test", supplied_joint_distribution=True,
            ),
        ),
        booking_options=tuple(),
        evaluation_date=date(2025, 9, 1),
        validation_mode="development",
        currency="USD",
    )
    result = solve_stochastic(request)
    assert result.status.value == "OPTIMAL"
    assert result.selected_plan.candidate_id == "A"
    assert set(result.equivalent_optimal_candidate_ids) == {"A", "B"}


def _candidate(candidate_id: str, costs: tuple[float, ...], expected: float, feasible: bool = True):
    from sprint3.optimization.cargo_request.schemas import ScenarioCostBreakdown
    scenarios = tuple(
        ScenarioCostBreakdown(
            f"s{i}", 1.0 / len(costs), cost, 0, 0, 0, 0, 0, 0, 0, 0, 0,
            cost, "USD", 0, feasible,
        )
        for i, cost in enumerate(costs)
    )
    breakdown = ExpectedCostBreakdown(expected, expected, 0, "USD", scenarios)
    option = BookingOption(
        candidate_id, 0, BookingAlternative.NOW,
        spot_freight_rate=Decimal("100"),
    )
    return StochasticCandidatePlan(
        candidate_id, object(), option, breakdown,
        RiskMetrics(expected, min(costs), max(costs), expected, 0, 0),
        FeasibilityStatus.FEASIBLE,
        classification=DataClassification.SYNTHETIC,
    )


def test_q50_candidate_differs_from_expected_cost_optimum():
    a = _candidate("A", (50.0, 150.0), 100.0)
    b = _candidate("B", (80.0, 80.0), 80.0)
    freight = FreightScenario("f1", "q50", Decimal("100"), 1.0)
    joint = JointScenario(
        "f1:joint", freight, None, 1.0,
        DependencePolicy.SUPPLIED_JOINT, "synthetic", supplied_joint_distribution=True,
    )
    request = StochasticOptimizationInput(
        cargo=CargoRequest("c", 100, "coal", "WMT"),
        candidate_plans=(a, b),
        freight_scenarios=(freight,),
        congestion_scenarios=tuple(),
        joint_scenarios=(joint,),
        booking_options=tuple(),
        evaluation_date=date(2025, 9, 1),
        validation_mode="development",
        currency="USD",
    )
    result = solve_stochastic(request)
    assert result.selected_plan.candidate_id == "B"


def test_all_positive_probability_scenarios_must_be_feasible():
    infeasible = _candidate("A", (100.0,), 100.0, feasible=False)
    freight = FreightScenario("f1", "q50", Decimal("100"), 1.0)
    joint = JointScenario(
        "f1:joint", freight, None, 1.0,
        DependencePolicy.SUPPLIED_JOINT, "synthetic", supplied_joint_distribution=True,
    )
    request = StochasticOptimizationInput(
        cargo=CargoRequest("c", 100, "coal", "WMT"),
        candidate_plans=(infeasible,),
        freight_scenarios=(freight,),
        congestion_scenarios=tuple(),
        joint_scenarios=(joint,),
        booking_options=tuple(),
        evaluation_date=date(2025, 9, 1),
        validation_mode="development",
        currency="USD",
    )
    result = solve_stochastic(request)
    assert result.status.value == "INFEASIBLE"


def test_fixed_seed_randomized_stochastic_solver_matches_oracle():
    rng = random.Random(7107)
    freight = FreightScenario("f1", "q50", Decimal("100"), 1.0)
    joint = JointScenario(
        "f1:joint", freight, None, 1.0,
        DependencePolicy.SUPPLIED_JOINT, "synthetic", supplied_joint_distribution=True,
    )
    for _ in range(20):
        candidates = tuple(
            _candidate(
                candidate_id,
                (rng.uniform(80.0, 120.0), rng.uniform(80.0, 120.0)),
                0.0,
            )
            for candidate_id in ("A", "B", "C")
        )
        # Rebuild expected costs from hand-calculated scenario totals.
        normalized = []
        for candidate in candidates:
            costs = candidate.cost_breakdown.scenario_costs
            expected = sum(cost.probability_weight * cost.total_cost for cost in costs)
            breakdown = ExpectedCostBreakdown(expected, expected, 0.0, "USD", costs)
            normalized.append(
                StochasticCandidatePlan(
                    candidate.candidate_id,
                    candidate.complete_plan,
                    candidate.booking_option,
                    breakdown,
                    RiskMetrics(expected, expected, expected, expected, 0.0, 0.0),
                    FeasibilityStatus.FEASIBLE,
                    classification=DataClassification.SYNTHETIC,
                )
            )
        request = StochasticOptimizationInput(
            cargo=CargoRequest("c", 100, "coal", "WMT"),
            candidate_plans=tuple(normalized),
            freight_scenarios=(freight,),
            congestion_scenarios=tuple(),
            joint_scenarios=(joint,),
            booking_options=tuple(),
            evaluation_date=date(2025, 9, 1),
            validation_mode="development",
            currency="USD",
        )
        result = solve_stochastic(request)
        oracle = verify_stochastic_milp_result(request, result)
        assert oracle.verified


def test_bounded_booking_candidate_generation_crosses_plan_and_booking_alternatives():
    now = BookingOption("now", 0, BookingAlternative.NOW, spot_freight_rate=Decimal("100"))
    forecast30 = FrozenForecastAdapter().predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 30
    )
    forecast60 = FrozenForecastAdapter().predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 60
    )
    plus30 = BookingOption("30", 30, BookingAlternative.AFTER_30_DAYS, forecast=forecast30)
    plus60 = BookingOption("60", 60, BookingAlternative.AFTER_60_DAYS, forecast=forecast60)
    ids = generate_bounded_booking_candidate_ids(
        ("direct", "lighterage", "transshipment"),
        (now, plus30, plus60),
    )
    assert len(ids) == 9
    assert "direct::now" in ids
    assert "transshipment::60" in ids


def test_operational_mode_rejects_synthetic_stochastic_candidate():
    candidate = _candidate("A", (100.0,), 100.0)
    freight = FreightScenario("f1", "q50", Decimal("100"), 1.0)
    joint = JointScenario(
        "f1:joint", freight, None, 1.0,
        DependencePolicy.SUPPLIED_JOINT, "synthetic", supplied_joint_distribution=True,
    )
    request = StochasticOptimizationInput(
        cargo=CargoRequest("c", 100, "coal", "WMT"),
        candidate_plans=(candidate,),
        freight_scenarios=(freight,),
        congestion_scenarios=tuple(),
        joint_scenarios=(joint,),
        booking_options=tuple(),
        evaluation_date=date(2025, 9, 1),
        validation_mode="operational",
        currency="USD",
    )
    result = solve_stochastic(request)
    assert result.status.value == "INFEASIBLE"


def test_forged_expected_cost_is_rejected():
    candidate = _candidate("A", (100.0, 200.0), 999.0)
    freight = FreightScenario("f1", "q50", Decimal("100"), 1.0)
    joint = JointScenario(
        "f1:joint", freight, None, 1.0,
        DependencePolicy.SUPPLIED_JOINT, "synthetic", supplied_joint_distribution=True,
    )
    request = StochasticOptimizationInput(
        cargo=CargoRequest("c", 100, "coal", "WMT"),
        candidate_plans=(candidate,),
        freight_scenarios=(freight,),
        congestion_scenarios=tuple(),
        joint_scenarios=(joint,),
        booking_options=tuple(),
        evaluation_date=date(2025, 9, 1),
        validation_mode="development",
        currency="USD",
    )
    result = solve_stochastic(request)
    assert result.status.value == "INFEASIBLE"
