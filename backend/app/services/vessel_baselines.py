from dataclasses import replace
from decimal import Decimal
from math import isclose

from sprint3.optimization.cargo_request.schemas import BaselineDecision, BaselinePolicy, HandlingMode, WeightBasis
from sprint3.optimization.physical_feasibility.vessel_intake import convert_quantity_basis
from sprint3.optimization.supporting_modules.baseline import compare_costs, evaluate_b0, evaluate_b1
from sprint3.validation.deterministic_demo import _cost_schedule

POLICIES = (BaselinePolicy.B0_NAIVE_SPOT, BaselinePolicy.B1_RULE_OF_THUMB)


def unavailable_baselines(reason, optimized_cost=None):
    return [{
        "policy": policy.value, "vessel": None, "baseline_cost": None,
        "optimized_cost": optimized_cost, "currency": "USD", "savings": None,
        "savings_percent": None, "component_differences": [], "reason": reason,
    } for policy in POLICIES]


def component_amounts(breakdown):
    amounts = {}
    for line in breakdown.lines:
        amounts[line.cost_code] = amounts.get(line.cost_code, 0.0) + line.amount
    return amounts


def haldia_baselines(lighterage_request, candidate, selected):
    rows = unavailable_baselines(
        "No feasible, comparable B1 lighterage plan for this shipment.",
        selected.total_cost if selected else None,
    )
    rows[0]["reason"] = "B0 is the Paradip immediate-spot policy."
    if not lighterage_request or not selected or not candidate:
        return rows

    mother = lighterage_request.mother_leg
    lighter = lighterage_request.lightered_cargo_leg
    spot = next((line for line in mother.cost_parameters if line.cost_code == "freight"), None)
    if not spot or spot.unit_basis != "USD/DMT" or spot.amount <= 0:
        rows[1]["reason"] = "B1 needs a compatible immediate freight rate."
        return rows

    policy = evaluate_b1(
        lighterage_request.cargo, vessels=(mother.vessel, lighter.vessel),
        port=lighterage_request.destination_port, spot_freight_rate=Decimal(str(spot.amount)),
        decision_origin=lighterage_request.evaluation_date, lighterage_request=lighterage_request,
    )
    if (
        not policy.feasible or policy.expected_cost is None or not policy.deadline_compliant
        or policy.transportation_mode is not HandlingMode.LIGHTERAGE
        or policy.vessel_class != mother.vessel.vessel_class
        or policy.cost_currency != candidate.cost_breakdown.currency
        or not isclose(policy.expected_cost, candidate.total_cost, rel_tol=0, abs_tol=1e-6)
    ):
        rows[1]["reason"] = "B1 did not match the verified lighterage plan and charges."
        return rows

    baseline_components = component_amounts(candidate.cost_breakdown)
    optimized_components = component_amounts(selected.cost_breakdown)
    baseline = replace(policy, expected_cost=candidate.total_cost, cost_breakdown=baseline_components)
    optimized = replace(
        policy, policy=BaselinePolicy.FREIGHTIQ, expected_cost=selected.total_cost,
        cost_breakdown=optimized_components,
    )
    amount, percent = compare_costs(optimized, baseline)
    rows[1].update(
        vessel=f"{mother.vessel.vessel_class} and {lighter.vessel.vessel_class} · Lighterage",
        baseline_cost=baseline.expected_cost, savings=amount, savings_percent=percent,
        reason=None if amount is not None else "Savings unavailable because the baseline cost is zero.",
        component_differences=[{
            "component": code, "baseline": baseline_components.get(code, 0),
            "optimized": optimized_components.get(code, 0),
            "difference": baseline_components.get(code, 0) - optimized_components.get(code, 0),
        } for code in sorted(baseline_components.keys() | optimized_components.keys())],
    )
    return rows


def direct_baselines(cargo, date, port, vessels, result, *, rejected_by_vessel=None):
    selected = result.selected_plan
    is_paradip = port.port_id == "synthetic-paradip"
    rows = unavailable_baselines(
        "The policy has no eligible priced candidate in this shipment." if selected
        else "No verified feasible direct recommendation for this shipment.",
        selected.total_cost if selected else None,
    )
    if not is_paradip:
        rows[0]["reason"] = "B0 is the Paradip immediate-spot policy and does not match this destination."
    if not selected:
        return rows

    # B1's capacity rule expects a wet parcel. Keep both policies on the same normalized cargo.
    wet = replace(cargo, weight_basis=WeightBasis.WMT, quantity_tonnes=convert_quantity_basis(
        cargo.quantity_tonnes, from_basis=cargo.weight_basis,
        to_basis=WeightBasis.WMT, moisture_percent=cargo.moisture_percent,
    ))
    # Both policies use the Panamax spot input from this shipment's synthetic schedule.
    spot = next(charge for charge in _cost_schedule("Panamax").charges if charge.cost_code == "freight")
    spot = Decimal(str(spot.amount))
    panamax = next((vessel for vessel in vessels if vessel.vessel_class == "Panamax"), None)
    b0 = evaluate_b0(wet, panamax=panamax, paradip=port, spot_freight_rate=spot,
                     decision_origin=date) if is_paradip and panamax else None
    b1 = evaluate_b1(wet, vessels=vessels, port=port, spot_freight_rate=spot, decision_origin=date)
    optimized = BaselineDecision(
        BaselinePolicy.FREIGHTIQ, cargo.request_id, date, selected.vessel_class,
        selected.port_id, selected.berth_id, HandlingMode.DIRECT, 0, True, selected.total_cost,
        None, selected.currency, component_amounts(selected.cost_breakdown),
        True, selected.provenance, selected.classification,
    )
    for row, policy in zip(rows, (b0, b1), strict=True):
        if policy is None:
            if is_paradip:
                row["reason"] = "B0 requires Panamax in the selected vessel set."
            continue
        row["vessel"] = policy.vessel_class
        if not policy.feasible:
            row["reason"] = " ".join(policy.rejection_reasons) or "The baseline policy is infeasible."
            continue
        # The policy selects the vessel. Reuse the verified, completely priced candidate.
        plan = next((item for item in result.candidate_plans
                     if item.vessel.vessel_class == policy.vessel_class), None)
        if not plan and rejected_by_vessel and policy.vessel_class in rejected_by_vessel:
            row["reason"] = "The baseline vessel was excluded. " + " ".join(rejected_by_vessel[policy.vessel_class])
            continue
        if not plan or plan.candidate_id not in result.feasible_candidate_ids:
            reasons = result.diagnostics.get("candidate_rejection_reasons", {})
            row["reason"] = " ".join(reasons.get(plan.candidate_id, ())) if plan else row["reason"]
            row["reason"] = row["reason"] or "The policy's selected vessel failed full feasibility."
            continue
        costs = plan.cost_breakdown
        if (
            costs is None or plan.cargo != cargo or policy.port_id != selected.port_id
            or policy.berth_id != selected.berth_id or policy.decision_origin != date
            or policy.transportation_mode is not HandlingMode.DIRECT or policy.booking_offset_days != 0
            or costs.currency != selected.currency
        ):
            row["reason"] = "Baseline and optimized plan do not share the same shipment or cost scope."
            continue
        components = component_amounts(costs)
        if components.keys() != optimized.cost_breakdown.keys():
            row["reason"] = "Baseline and optimized plan lack matching cost components."
            continue
        baseline = replace(policy, expected_cost=costs.total_amount, cost_breakdown=components)
        amount, percent = compare_costs(optimized, baseline)
        row.update(
            baseline_cost=baseline.expected_cost, savings=amount, savings_percent=percent,
            reason="Savings unavailable because the baseline cost is zero." if amount is None else None,
            component_differences=[{
                "component": code, "baseline": value, "optimized": optimized.cost_breakdown[code],
                "difference": value - optimized.cost_breakdown[code],
            } for code, value in components.items()],
        )
    return rows

