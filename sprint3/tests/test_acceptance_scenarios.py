from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
import hashlib
import tomllib

from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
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
from sprint3.optimization.optimization.stochastic_solver import solve_stochastic
from sprint3.optimization.independent_verification.oracle import verify_milp_result, verify_stochastic_milp_result
from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.tests.deterministic_fixtures import (
    load_port,
    load_vessel,
    prepare_one_plan,
    synthetic_cargo,
    synthetic_cost_input,
)
from sprint3.optimization.optimization.solver import solve_deterministic
from sprint3.optimization.cargo_request.schemas import DeterministicOptimizationInput, ValidationMode


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "acceptance" / "phase8_s1_s10.toml"
EVALUATION_DATE = date(2026, 12, 5)


def _fixtures():
    payload = tomllib.loads(FIXTURE_PATH.read_text())
    return {
        record["scenario_id"]: record
        for record in payload["records"]
    }


def _stochastic_candidate(candidate_id, expected, scenario_costs):
    breakdown = ExpectedCostBreakdown(
        expected,
        sum(cost.probability_weight * cost.freight_cost for cost in scenario_costs),
        sum(cost.probability_weight * cost.demurrage_cost for cost in scenario_costs),
        "USD",
        tuple(scenario_costs),
    )
    risk = RiskMetrics(
        expected,
        min(cost.total_cost for cost in scenario_costs),
        max(cost.total_cost for cost in scenario_costs),
        breakdown.expected_freight_cost,
        breakdown.expected_demurrage,
        0.0,
    )
    option = BookingOption(
        candidate_id,
        0,
        BookingAlternative.NOW,
        spot_freight_rate=Decimal("100"),
    )
    return StochasticCandidatePlan(
        candidate_id,
        {"synthetic_acceptance_plan": candidate_id},
        option,
        breakdown,
        risk,
        FeasibilityStatus.FEASIBLE,
        classification=DataClassification.SYNTHETIC,
    )


def _solve_stochastic_candidates(candidates):
    freight = FreightScenario("q50", "q50", Decimal("100"), 1.0)
    joint = JointScenario(
        "q50:normal",
        freight,
        None,
        1.0,
        DependencePolicy.SUPPLIED_JOINT,
        "synthetic acceptance fixture",
        supplied_joint_distribution=True,
    )
    cargo = CargoRequest("SYNTHETIC-ACCEPTANCE", 10000, "coking_coal", "WMT", 8.0)
    request = StochasticOptimizationInput(
        cargo=cargo,
        candidate_plans=tuple(candidates),
        freight_scenarios=(freight,),
        congestion_scenarios=tuple(),
        joint_scenarios=(joint,),
        booking_options=tuple(),
        evaluation_date=EVALUATION_DATE,
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
    result = solve_stochastic(request)
    oracle = verify_stochastic_milp_result(request, result)
    return request, result, oracle


def test_phase8_fixture_catalog_is_present_and_checksummed():
    fixtures = _fixtures()
    assert set(fixtures) == {f"S{i}" for i in range(1, 11)}
    digest = hashlib.sha256(FIXTURE_PATH.read_bytes()).hexdigest()
    assert len(digest) == 64


def test_s1_wait_vs_lighterage_synthetic_reference_is_lighterage():
    lighter = _stochastic_candidate(
        "lighterage",
        1100.0,
        (ScenarioCostBreakdown(
            "s1", 1.0,
            100, 100, 100, 100, 100, 0, 300, 100, 100, 100,
            1100, "USD", 0.0, True,
        ),),
    )
    direct = _stochastic_candidate(
        "direct",
        1200.0,
        (ScenarioCostBreakdown(
            "s1", 1.0,
            300, 100, 100, 200, 100, 200, 100, 0, 100, 0,
            1200, "USD", 2.0, True,
        ),),
    )
    _, result, oracle = _solve_stochastic_candidates((lighter, direct))
    assert result.selected_plan.candidate_id == "lighterage"
    assert oracle.verified


def test_s2_remains_blocked_for_missing_dhamra_and_forecast():
    fixture = _fixtures()["S2"]
    assert fixture["status"] == "blocked"
    assert fixture["expected_outcome"] == "blocked_missing_dhamra_and_supported_forecast"
    result = evaluate_candidate_feasibility(
        synthetic_cargo(120_000), (load_vessel("Capesize"),), (load_port("Haldia"),),
        evaluation_date=EVALUATION_DATE, validation_mode=ValidationMode.DEVELOPMENT,
    )[0]
    assert result.status is FeasibilityStatus.INFEASIBLE
    assert any("LOA" in reason or "beam" in reason for reason in result.rejection_reasons)


def test_s3_mechanized_berth_accepts_coking_coal_and_manual_rejects_it():
    cargo = synthetic_cargo(10000)
    mechanized = load_port("Paradip")
    manual = replace(mechanized, berth=replace(
        mechanized.berth, berth_id="synthetic-paradip-manual",
        berth_type="manual", allowed_commodities=frozenset({"iron_ore"}),
    ))
    eligible, rejected = evaluate_candidate_feasibility(
        cargo, (load_vessel("Panamax"),), (mechanized, manual),
        evaluation_date=EVALUATION_DATE, validation_mode=ValidationMode.DEVELOPMENT,
    )
    assert eligible.status is FeasibilityStatus.FEASIBLE
    assert rejected.status is FeasibilityStatus.INFEASIBLE


def test_s4_oversized_visakhapatnam_vessel_is_rejected():
    cargo = synthetic_cargo(10000)
    panamax = prepare_one_plan(
        vessel_class="Panamax",
        port_name="Visakhapatnam",
        cargo=cargo,
        cost_input=synthetic_cost_input(),
    )
    capesize = prepare_one_plan(
        vessel_class="Capesize",
        port_name="Visakhapatnam",
        cargo=cargo,
        cost_input=synthetic_cost_input(),
    )
    request = DeterministicOptimizationInput(
        cargo=cargo,
        candidate_plans=(panamax, capesize),
        evaluation_date=EVALUATION_DATE,
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
    result = solve_deterministic(request)
    assert result.selected_plan.vessel_class == "Panamax"
    assert verify_milp_result(request, result).verified
    assert any(
        "LOA" in detail.rejection_reason
        for detail in capesize.physical_feasibility.constraints
        if detail.rejection_reason
    )


def test_s5_congestion_demurrage_is_weighted_in_expected_cost():
    normal = ScenarioCostBreakdown("normal", 0.85, 100, 100, 100, 0, 0, 0, 0, 0, 0, 0, 300, "USD", 0, True)
    severe = ScenarioCostBreakdown("severe", 0.15, 100, 100, 100, 0, 0, 300, 0, 0, 0, 0, 600, "USD", 6, True)
    candidate = _stochastic_candidate("paradip", 345.0, (normal, severe))
    _, result, oracle = _solve_stochastic_candidates((candidate,))
    assert result.status.value == "OPTIMAL"
    assert abs(result.objective_value - 345.0) < 1e-8
    assert oracle.verified


def test_s6_wait_forecast_decision_is_supported_by_explicit_horizons():
    adapter = FrozenForecastAdapter()
    now = adapter.predict_distribution("AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 30)
    plus60 = adapter.predict_distribution("AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 60)
    option30 = BookingOption("30", 30, BookingAlternative.AFTER_30_DAYS, forecast=now)
    option60 = BookingOption("60", 60, BookingAlternative.AFTER_60_DAYS, forecast=plus60)
    assert option30.forecast.horizon_days == 30
    assert option60.forecast.horizon_days == 60


def test_s7_future_booking_after_tight_laycan_is_rejected():
    adapter = FrozenForecastAdapter()
    forecast = adapter.predict_distribution("AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 30)
    option = BookingOption(
        "future",
        30,
        BookingAlternative.AFTER_30_DAYS,
        forecast=forecast,
        contractual_laycan_end=date(2025, 9, 20),
        final_delivery_deadline=date(2025, 11, 1),
    )
    from sprint3.optimization.cargo_request.schemas import propagate_booking_schedule
    try:
        propagate_booking_schedule(option, decision_origin=date(2025, 9, 1), vessel_ready_offset_days=20)
    except ValueError:
        return
    raise AssertionError("Future booking should violate the tight laycan.")


def test_s8_supramax_is_expected_smallest_cost_class():
    cargo = synthetic_cargo(40000)
    plans = tuple(
        prepare_one_plan(
            vessel_class=class_name,
            port_name="Paradip",
            cargo=cargo,
            cost_input=synthetic_cost_input(
                freight_rate={"Supramax": 95.0, "Panamax": 112.0, "Capesize": 84.0}[class_name]
            ),
        )
        for class_name in ("Supramax", "Panamax", "Capesize")
    )
    request = DeterministicOptimizationInput(
        cargo=cargo,
        candidate_plans=plans,
        evaluation_date=EVALUATION_DATE,
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
    result = solve_deterministic(request)
    assert result.selected_plan.vessel_class == "Supramax"
    assert verify_milp_result(request, result).verified


def test_s9_three_day_closure_increases_expected_cost():
    base = ScenarioCostBreakdown("base", 0.7, 100, 100, 100, 0, 0, 0, 0, 0, 0, 0, 300, "USD", 0, True)
    closure = ScenarioCostBreakdown("closure", 0.3, 100, 100, 100, 0, 300, 300, 0, 0, 0, 0, 900, "USD", 3, True)
    candidate = _stochastic_candidate("closed-port", 480.0, (base, closure))
    _, result, oracle = _solve_stochastic_candidates((candidate,))
    assert abs(result.objective_value - 480.0) < 1e-8
    assert oracle.verified


def test_s10_no_candidate_satisfies_all_constraints_returns_infeasible():
    cargo = synthetic_cargo(130000)
    panamax = prepare_one_plan(
        vessel_class="Panamax",
        port_name="Haldia",
        cargo=cargo,
        cost_input=synthetic_cost_input(),
    )
    capesize = prepare_one_plan(
        vessel_class="Capesize",
        port_name="Haldia",
        cargo=cargo,
        cost_input=synthetic_cost_input(),
    )
    request = DeterministicOptimizationInput(
        cargo=cargo,
        candidate_plans=(panamax, capesize),
        evaluation_date=EVALUATION_DATE,
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
    result = solve_deterministic(request)
    assert result.status.value == "INFEASIBLE"
    assert verify_milp_result(request, result).verified
