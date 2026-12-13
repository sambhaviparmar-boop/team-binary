"""Synthetic-only tide, lighterage, transshipment, solver, and oracle demonstration."""

import json

from sprint3.optimization.independent_verification.oracle import verify_transportation_result
from sprint3.optimization.cargo_request.schemas import WeightBasis
from sprint3.optimization.optimization.solver import solve_transportation_candidates
from sprint3.optimization.physical_feasibility.vessel_intake import maximum_cargo_intake
from sprint3.tests.transfer_fixtures import (
    cargo,
    direct_plan,
    lighterage_plan,
    port,
    tide_slot,
    transshipment_plan,
    transportation_request,
    vessel,
    waiting_decision,
)


def _cost_lines(plan) -> list[dict[str, object]]:
    return [
        {
            "scope": line.scope_id,
            "code": line.cost_code,
            "quantity": line.quantity,
            "quantity_unit": line.quantity_unit,
            "rate": line.unit_rate,
            "rate_unit": line.rate_unit,
            "amount": line.amount,
            "currency": line.currency,
            "source": line.provenance.source_reference,
            "source_tag": line.source_tag,
            "verification_status": line.verification_status,
        }
        for line in plan.cost_breakdown.lines
    ]


def main() -> None:
    request_cargo = cargo()
    options = (
        direct_plan(candidate_id="synthetic-direct-handymax"),
        lighterage_plan(candidate_id="synthetic-panamax-lighterage"),
        transshipment_plan(candidate_id="synthetic-dhamra-transshipment"),
    )
    request = transportation_request(*options)
    result = solve_transportation_candidates(request)
    comparison = verify_transportation_result(request, result)

    panamax = vessel("Panamax")
    port_limit = 7.8
    intake = maximum_cargo_intake(panamax, port_limit)
    restricted_direct = waiting_decision(
        panamax,
        request_cargo,
        selected_slot=tide_slot(),
    )

    output = {
        "contract_version": "sprint3-phase5-demo-v1",
        "evidence_classification": "synthetic development evidence",
        "operational_recommendation": False,
        "official_acceptance_scenarios_executed": [],
        "cargo": {
            "request_id": request_cargo.request_id,
            "commodity": request_cargo.commodity,
            "quantity": request_cargo.quantity_tonnes,
            "unit": request_cargo.weight_basis.value,
            "moisture_percent": request_cargo.moisture_percent,
            "dry_quantity_dmt": request_cargo.quantity_tonnes
            * (1 - request_cargo.moisture_percent / 100)
            if request_cargo.weight_basis is WeightBasis.WMT
            else request_cargo.quantity_tonnes,
            "source_tag": "synthetic",
        },
        "synthetic_tide_example": {
            "port_id": port("Haldia").port_id,
            "slot_id": "synthetic-haldia-neap-01",
            "draft_limit_m": port_limit,
            "source_status": "synthetic_test_only",
            "note": "The 7.8 m value is used only as an illustrative test input, not a tide observation.",
            "panamax_max_intake_wmt": intake.maximum_cargo_tonnes,
            "direct_panamax_status": restricted_direct.feasibility_status.value,
            "direct_panamax_rejection_reasons": list(restricted_direct.rejection_reasons),
        },
        "candidates": [
            {
                "candidate_id": plan.candidate_id,
                "mode": plan.mode.value,
                "status": plan.feasibility_status.value,
                "origin_port_id": plan.legs[0].origin.port_id,
                "destination_port_id": plan.legs[-1].destination.port_id,
                "cost": plan.total_cost,
                "currency": plan.cost_breakdown.currency,
                "legs": [
                    {
                        "leg_id": leg.leg_id,
                        "vessel_id": leg.vessel.vessel_id,
                        "vessel_class": leg.vessel.vessel_class,
                        "origin_port_id": leg.origin.port_id,
                        "destination_port_id": leg.destination.port_id,
                        "cargo_quantity": leg.cargo_quantity_tonnes,
                        "unit": leg.weight_basis.value,
                    }
                    for leg in plan.legs
                ],
                "cost_lines": _cost_lines(plan),
                "rejection_reasons": list(plan.rejection_reasons),
                "source_tags": sorted({source.data_status.value for source in plan.provenance}),
            }
            for plan in options
        ],
        "optimization": {
            "status": result.status.value,
            "solver": result.solver_name,
            "solver_version": result.solver_version,
            "objective_value": result.objective_value,
            "currency": result.currency,
            "selected_candidate_id": (
                result.selected_plan.candidate_id if result.selected_plan else None
            ),
            "runner_up_candidate_id": result.runner_up_candidate_id,
            "runner_up_cost": result.runner_up_cost,
            "equivalent_optimal_candidate_ids": list(
                result.equivalent_optimal_candidate_ids
            ),
            "rejected_candidates": [
                {
                    "candidate_id": plan.candidate_id,
                    "status": plan.feasibility_status.value,
                    "reasons": list(plan.rejection_reasons),
                }
                for plan in result.rejected_candidates
            ],
        },
        "independent_oracle": {
            "verified": comparison.verified,
            "mismatches": list(comparison.mismatches),
            "optimal_candidate_ids": list(
                comparison.oracle_result.optimal_candidate_ids
            ),
            "feasible_candidate_ids": list(
                comparison.oracle_result.feasible_candidate_ids
            ),
        },
        "limitations": [
            "All vessel, port, tide, transfer, time, and cost values are isolated synthetic test inputs.",
            "The linear draft approximation is not a certified hydrostatic calculation.",
            "No real tide schedule, berth service, commercial tariff, or operational recommendation is represented.",
            "Forecast and stochastic optimization are not included.",
        ],
    }
    print(json.dumps(output, indent=2, sort_keys=True))
    if not comparison.verified:
        raise SystemExit("Synthetic solver result did not match the independent oracle.")


if __name__ == "__main__":
    main()
