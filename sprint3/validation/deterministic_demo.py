"""Synthetic-only direct-shipping MILP and independent oracle demonstration."""

import json
from datetime import date
from pathlib import Path

from sprint3.optimization.reference_data.config import load_port_constraints, load_vessel_specs
from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.optimization.independent_verification.oracle import verify_milp_result
from sprint3.optimization.cargo_request.schemas import (
    CandidateCostInput,
    CargoRequest,
    CostParameters,
    DataStatus,
    DeterministicOptimizationInput,
    Provenance,
    ValidationMode,
    WeightBasis,
)
from sprint3.optimization.optimization.solver import (
    direct_candidate_id,
    prepare_direct_candidate_plans,
    solve_deterministic,
)
from sprint3.optimization.physical_feasibility.vessel_intake import maximum_cargo_intake


FIXTURE_DIR = Path(__file__).resolve().parents[2] / "sprint3" / "tests" / "fixtures"
EVALUATION_DATE = date(2026, 12, 5)


def _cost_schedule(vessel_class: str) -> CandidateCostInput:
    provenance = Provenance(
        "synthetic-only CLI demonstration schedule",
        DataStatus.ASSUMED,
        effective_from=date(2026, 1, 1),
        effective_to=date(2027, 12, 31),
    )
    freight = {"Panamax": 112.0, "Supramax": 98.0, "Capesize": 84.0}[vessel_class]
    lines = (
        CostParameters(
            "freight", freight, "USD", "USD/DMT",
            provenance, "synthetic_test_only", "synthetic",
        ),
        CostParameters(
            "port_charge", 500.0, "USD", "USD/call",
            provenance, "synthetic_test_only", "synthetic",
        ),
        CostParameters(
            "handling", 2.0, "USD", "USD/tonne",
            provenance, "synthetic_test_only", "synthetic",
            quantity_basis=WeightBasis.DMT,
        ),
        CostParameters(
            "waiting", 10.0, "USD", "USD/day",
            provenance, "synthetic_test_only", "synthetic",
        ),
        CostParameters(
            "demurrage", 20.0, "USD", "USD/day",
            provenance, "synthetic_test_only", "synthetic",
        ),
    )
    return CandidateCostInput(
        charges=lines,
        waiting_days=1.5,
        demurrage_days=0.5,
        additional_quantities={},
    )


def main() -> None:
    cargo = CargoRequest(
        request_id="synthetic-demo-cargo",
        quantity_tonnes=10_000,
        commodity="coking_coal",
        weight_basis=WeightBasis.WMT,
        moisture_percent=8.0,
    )
    vessels = tuple(
        vessel
        for vessel in load_vessel_specs(FIXTURE_DIR / "vessel_specs.toml")
        if vessel.vessel_class in {"Panamax", "Supramax", "Capesize"}
    )
    port = next(
        candidate
        for candidate in load_port_constraints(
            FIXTURE_DIR / "port_berth_constraints.toml"
        )
        if candidate.port_name == "Paradip"
    )
    candidate_costs: dict[str, CandidateCostInput] = {}
    for vessel in vessels:
        feasibility = evaluate_candidate_feasibility(
            cargo,
            (vessel,),
            (port,),
            evaluation_date=EVALUATION_DATE,
            validation_mode=ValidationMode.DEVELOPMENT,
        )[0]
        candidate_costs[direct_candidate_id(feasibility)] = _cost_schedule(
            vessel.vessel_class
        )

    plans = prepare_direct_candidate_plans(
        cargo,
        vessels,
        (port,),
        candidate_costs,
        evaluation_date=EVALUATION_DATE,
        validation_mode=ValidationMode.DEVELOPMENT,
    )
    request = DeterministicOptimizationInput(
        cargo=cargo,
        candidate_plans=plans,
        evaluation_date=EVALUATION_DATE,
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )
    result = solve_deterministic(request)
    comparison = verify_milp_result(request, result)
    if not comparison.verified:
        raise RuntimeError(
            "Independent oracle did not verify the MILP: "
            + "; ".join(comparison.mismatches)
        )

    output = {
        "evidence_classification": "synthetic development only",
        "operational_recommendation": False,
        "official_acceptance_scenarios_executed": [],
        "cargo": {
            "quantity": cargo.quantity_tonnes,
            "basis": cargo.weight_basis.value,
            "commodity": cargo.commodity,
            "moisture_percent": cargo.moisture_percent,
        },
        "solver": {
            "status": result.status.value,
            "name": result.solver_name,
            "version": result.solver_version,
            "objective_usd": result.objective_value,
            "variable_count": result.variable_count,
            "constraint_count": result.constraint_count,
            "feasible_candidate_ids": result.feasible_candidate_ids,
            "equivalent_optimal_candidate_ids": result.equivalent_optimal_candidate_ids,
        },
        "selected_plan": (
            {
                "candidate_id": result.selected_plan.candidate_id,
                "vessel_class": result.selected_plan.vessel_class,
                "port_id": result.selected_plan.port_id,
                "classification": result.selected_plan.classification.value,
                "provenance": [
                    {
                        "source_reference": source.source_reference,
                        "data_status": source.data_status.value,
                        "effective_from": (
                            source.effective_from.isoformat()
                            if source.effective_from is not None
                            else None
                        ),
                        "effective_to": (
                            source.effective_to.isoformat()
                            if source.effective_to is not None
                            else None
                        ),
                    }
                    for source in result.selected_plan.provenance
                ],
                "cost_breakdown": [
                    {
                        "cost_code": line.cost_code,
                        "quantity": line.quantity,
                        "quantity_unit": line.quantity_unit,
                        "unit_rate": line.unit_rate,
                        "rate_unit": line.rate_unit,
                        "amount": line.amount,
                        "currency": line.currency,
                        "source_tag": line.source_tag,
                        "source_reference": line.provenance.source_reference,
                        "included_in_freight": line.included_in_freight,
                    }
                    for line in result.selected_plan.cost_breakdown.lines
                ],
            }
            if result.selected_plan is not None
            else None
        ),
        "maximum_intake_by_candidate_wmt": {
            vessel.vessel_class: maximum_cargo_intake(
                vessel, port.max_draft_m
            ).maximum_cargo_tonnes
            for vessel in vessels
            if port.max_draft_m is not None
        },
        "rejected_candidates": [
            {
                "candidate_id": plan.candidate_id,
                "vessel_class": plan.vessel.vessel_class,
                "reasons": result.diagnostics["candidate_rejection_reasons"].get(
                    plan.candidate_id, []
                ),
            }
            for plan in result.rejected_candidates
        ],
        "independent_oracle": {
            "verified": comparison.verified,
            "objective_usd": comparison.oracle_result.objective_value,
            "optimal_candidate_ids": comparison.oracle_result.optimal_candidate_ids,
            "mismatches": comparison.mismatches,
        },
    }
    print(json.dumps(output, indent=2))
    if not comparison.verified:
        raise SystemExit("Deterministic oracle disagreement.")


if __name__ == "__main__":
    main()
