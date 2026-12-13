"""Synthetic explainable recommendation generated from an actual deterministic solver."""

from datetime import date
from pathlib import Path

from decimal import Decimal
from sprint3.optimization.final_recommendation.api_contract import build_recommendation_response
from sprint3.optimization.final_recommendation.explainer import explain_deterministic_result
from sprint3.optimization.independent_verification.oracle import verify_milp_result
from sprint3.optimization.cargo_request.schemas import DeterministicOptimizationInput, ValidationMode
from sprint3.optimization.optimization.solver import solve_deterministic
from sprint3.tests.deterministic_fixtures import prepare_one_plan, synthetic_cargo, synthetic_cost_input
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
from sprint3.optimization.independent_verification.oracle import verify_stochastic_milp_result
from sprint3.optimization.final_recommendation.explainer import explain_stochastic_result


def main(*, report_dir: Path | None = None) -> None:
    cargo = synthetic_cargo(10_000)
    panamax = prepare_one_plan(
        vessel_class="Panamax",
        port_name="Paradip",
        cargo=cargo,
        cost_input=synthetic_cost_input(freight_rate=112.0),
    )
    supramax = prepare_one_plan(
        vessel_class="Supramax",
        port_name="Paradip",
        cargo=cargo,
        cost_input=synthetic_cost_input(freight_rate=98.0),
    )
    request = DeterministicOptimizationInput(
        cargo=cargo,
        candidate_plans=(panamax, supramax),
        evaluation_date=date(2026, 12, 5),
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
    result = solve_deterministic(request)
    oracle = verify_milp_result(request, result)
    explanation = explain_deterministic_result(request, result)
    response = build_recommendation_response(
        request_id=cargo.request_id,
        run_id="phase10-synthetic-demo",
        explanation=explanation,
        currency="USD",
        oracle_verification={
            "verified": oracle.verified,
            "mismatches": list(oracle.mismatches),
        },
        data_classification="synthetic",
    )
    freight = FreightScenario("q50", "q50", Decimal("100"), 1.0)
    joint = JointScenario(
        "q50:synthetic",
        freight,
        None,
        1.0,
        DependencePolicy.SUPPLIED_JOINT,
        "synthetic phase10 demonstration",
        supplied_joint_distribution=True,
    )
    stochastic_candidates = []
    for candidate_id, expected in (("supramax-now", 900540.0), ("panamax-now", 1026540.0)):
        scenario = ScenarioCostBreakdown(
            "q50:synthetic", 1.0,
            expected - 540.0, 500.0, 40.0, 0.0, 0.0, 0.0,
            0.0, 0.0, 0.0, 0.0, expected, "USD", 1.0, True,
        )
        breakdown = ExpectedCostBreakdown(
            expected,
            scenario.freight_cost,
            scenario.demurrage_cost,
            "USD",
            (scenario,),
        )
        option = BookingOption(
            candidate_id,
            0,
            BookingAlternative.NOW,
            spot_freight_rate=Decimal("100"),
        )
        stochastic_candidates.append(
            StochasticCandidatePlan(
                candidate_id,
                {"synthetic": candidate_id},
                option,
                breakdown,
                RiskMetrics(expected, expected, expected, scenario.freight_cost, 0.0, 0.0),
                FeasibilityStatus.FEASIBLE,
                classification=DataClassification.SYNTHETIC,
            )
        )
    stochastic_request = StochasticOptimizationInput(
        cargo=CargoRequest("synthetic-stochastic", 10000, "coking_coal", "WMT", 8.0),
        candidate_plans=tuple(stochastic_candidates),
        freight_scenarios=(freight,),
        congestion_scenarios=tuple(),
        joint_scenarios=(joint,),
        booking_options=tuple(),
        evaluation_date=date(2026, 12, 5),
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
    stochastic_result = solve_stochastic(stochastic_request)
    stochastic_oracle = verify_stochastic_milp_result(stochastic_request, stochastic_result)
    stochastic_explanation = explain_stochastic_result(
        stochastic_request,
        stochastic_result,
        oracle_verification={
            "verified": stochastic_oracle.verified,
            "mismatches": list(stochastic_oracle.mismatches),
        },
    )
    stochastic_response = build_recommendation_response(
        request_id="synthetic-stochastic",
        run_id="phase11-stochastic-synthetic",
        explanation=stochastic_explanation,
        currency="USD",
        oracle_verification={
            "verified": stochastic_oracle.verified,
            "mismatches": list(stochastic_oracle.mismatches),
        },
        data_classification="synthetic",
    )
    if not (oracle.verified and stochastic_oracle.verified):
        raise SystemExit("Explainability demo oracle disagreement.")
    payload = response.to_json()
    print(payload)
    example_path = (
        Path(__file__).resolve().parents[2]
        / "sprint3"
        / "contracts"
        / "example_optimal_response.json"
    )
    if report_dir is None:
        example_path.write_text(payload + "\n")
    else:
        (report_dir / "deterministic_recommendation.json").write_text(payload + "\n")
    stochastic_payload = stochastic_response.to_json()
    print(stochastic_payload)
    report_path = Path(__file__).resolve().parents[2] / "sprint3" / "reports" / "stochastic_recommendation.json"
    if report_dir is not None:
        report_path = report_dir / report_path.name
    report_path.write_text(stochastic_payload + "\n")


if __name__ == "__main__":
    main()
