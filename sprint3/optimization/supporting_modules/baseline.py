"""Frozen B0 and B1 baselines plus synthetic Phase 9 comparison helpers."""

from __future__ import annotations

from decimal import Decimal
import math

from sprint3.optimization.cargo_request.schemas import (
    BaselineDecision,
    BaselinePolicy,
    CargoRequest,
    DataClassification,
    DataStatus,
    FeasibilityStatus,
    HandlingMode,
    Provenance,
    VesselSpec,
    PortConstraint,
)
from sprint3.optimization.transportation_alternatives.transfer_optimizer import LighterageRequest, evaluate_lighterage


SYNTHETIC_PROVENANCE = Provenance(
    "Phase 9 synthetic development baseline; no operational tariff",
    DataStatus.ASSUMED,
)


def evaluate_b0(
    cargo: CargoRequest,
    *,
    panamax: VesselSpec,
    paradip: PortConstraint,
    spot_freight_rate: Decimal,
    decision_origin,
    synthetic_demurrage_cost: float = 0.0,
) -> BaselineDecision:
    """Official proposed B0: Panamax + Paradip, spot at origin, no transfer optimization."""
    if spot_freight_rate is None or not isinstance(spot_freight_rate, Decimal) or spot_freight_rate <= 0:
        raise ValueError("B0 requires an explicit positive spot freight rate.")
    feasible = True
    reasons: list[str] = []
    if cargo.weight_basis.value == "WMT" and cargo.moisture_percent is None:
        feasible = False
        reasons.append("Missing moisture data.")
    dmt = cargo.quantity_tonnes if cargo.weight_basis.value == "DMT" else cargo.quantity_tonnes * (1 - cargo.moisture_percent / 100)
    if panamax.usable_cargo_capacity_tonnes is not None and dmt > panamax.usable_cargo_capacity_tonnes:
        feasible = False
        reasons.append("Cargo exceeds Panamax usable capacity.")
    if paradip.max_draft_m is not None and panamax.laden_draft_m is not None and panamax.laden_draft_m > paradip.max_draft_m:
        feasible = False
        reasons.append("Panamax laden draft exceeds Paradip limit.")
    freight_cost = float(Decimal(str(dmt)) * spot_freight_rate)
    expected = freight_cost + synthetic_demurrage_cost
    return BaselineDecision(
        BaselinePolicy.B0_NAIVE_SPOT,
        cargo.request_id,
        decision_origin,
        panamax.vessel_class,
        paradip.port_id,
        paradip.berth.berth_id if paradip.berth else None,
        HandlingMode.DIRECT,
        0,
        feasible,
        expected if feasible else None,
        expected if feasible else None,
        "USD",
        {"freight": freight_cost, "demurrage": synthetic_demurrage_cost, "total": expected},
        True,
        (SYNTHETIC_PROVENANCE,),
        DataClassification.SYNTHETIC,
        tuple(reasons),
    )


def evaluate_b1(
    cargo: CargoRequest,
    *,
    vessels: tuple[VesselSpec, ...],
    port: PortConstraint,
    spot_freight_rate: Decimal,
    decision_origin,
    synthetic_demurrage_cost: float = 0.0,
    lighterage_request: LighterageRequest | None = None,
) -> BaselineDecision:
    """Official proposed B1: largest class draft allows; immediate book; lighterage if draft violated."""
    if spot_freight_rate is None or not isinstance(spot_freight_rate, Decimal) or spot_freight_rate <= 0:
        raise ValueError("B1 requires an explicit positive spot freight rate.")
    if port.max_draft_m is None:
        return BaselineDecision(
            BaselinePolicy.B1_RULE_OF_THUMB, cargo.request_id, decision_origin, None,
            port.port_id, port.berth.berth_id if port.berth else None,
            HandlingMode.DIRECT, 0, False, None, None, "USD", {},
            False, (SYNTHETIC_PROVENANCE,), DataClassification.SYNTHETIC,
            ("Port draft is missing.",),
        )
    eligible = [
        vessel for vessel in vessels
        if vessel.laden_draft_m is not None
        and vessel.laden_draft_m <= port.max_draft_m
        and (vessel.usable_cargo_capacity_tonnes is None or cargo.quantity_tonnes <= vessel.usable_cargo_capacity_tonnes)
    ]
    if not eligible:
        # A cheaper-looking but uncosted transfer is not a feasible baseline.
        # Only a supplied, matching plan may enter the existing lighterage evaluator.
        if lighterage_request is not None:
            mother = lighterage_request.mother_leg.vessel
            if (
                lighterage_request.cargo != cargo
                or lighterage_request.destination_port != port
                or lighterage_request.evaluation_date != decision_origin
                or mother not in vessels
                or mother.laden_draft_m is None
                or mother.laden_draft_m <= port.max_draft_m
            ):
                raise ValueError("B1 lighterage request must match the cargo, destination, decision date and draft-violating vessel.")
            mother_freight = [
                rate for rate in lighterage_request.mother_leg.cost_parameters if rate.cost_code == "freight"
            ]
            if len(mother_freight) != 1 or (
                mother_freight[0].unit_basis != "USD/DMT"
                or Decimal(str(mother_freight[0].amount)) != spot_freight_rate
            ):
                raise ValueError("B1 mother-leg freight must match the immediate USD/DMT spot rate.")
            evaluation = evaluate_lighterage(lighterage_request)
            breakdown = evaluation.cost_breakdown
            if evaluation.status is FeasibilityStatus.FEASIBLE and breakdown is not None and not evaluation.cost_error:
                total = breakdown.total_amount + synthetic_demurrage_cost
                components: dict[str, float] = {}
                for line in breakdown.lines:
                    if not line.included_in_freight:
                        components[line.cost_code] = components.get(line.cost_code, 0.0) + line.amount
                components["demurrage"] = components.get("demurrage", 0.0) + synthetic_demurrage_cost
                return BaselineDecision(
                    BaselinePolicy.B1_RULE_OF_THUMB, cargo.request_id, decision_origin,
                    mother.vessel_class, port.port_id, port.berth.berth_id if port.berth else None,
                    HandlingMode.LIGHTERAGE, 0, True, total, total, breakdown.currency,
                    {**components, "total": total}, True,
                    (SYNTHETIC_PROVENANCE, *evaluation.decision.provenance), DataClassification.SYNTHETIC,
                )
            reasons = evaluation.reasons or ("Lighterage plan is not feasible and fully costed.",)
        else:
            reasons = ("No direct vessel fits; an explicit feasible and costed lighterage plan is required.",)
        return BaselineDecision(
            BaselinePolicy.B1_RULE_OF_THUMB, cargo.request_id, decision_origin, None,
            port.port_id, port.berth.berth_id if port.berth else None,
            HandlingMode.LIGHTERAGE, 0, False, None, None, "USD", {},
            False, (SYNTHETIC_PROVENANCE,), DataClassification.SYNTHETIC,
            reasons,
        )
    selected = max(eligible, key=lambda vessel: vessel.dwt_tonnes or 0)
    dmt = cargo.quantity_tonnes if cargo.weight_basis.value == "DMT" else cargo.quantity_tonnes * (1 - cargo.moisture_percent / 100)
    freight = float(Decimal(str(dmt)) * spot_freight_rate)
    total = freight + synthetic_demurrage_cost
    return BaselineDecision(
        BaselinePolicy.B1_RULE_OF_THUMB, cargo.request_id, decision_origin,
        selected.vessel_class, port.port_id, port.berth.berth_id if port.berth else None,
        HandlingMode.DIRECT, 0, True, total, total, "USD",
        {"freight": freight, "demurrage": synthetic_demurrage_cost, "total": total},
        True, (SYNTHETIC_PROVENANCE,), DataClassification.SYNTHETIC,
    )


def compare_costs(freightiq: BaselineDecision, baseline: BaselineDecision) -> tuple[float | None, float | None]:
    if not freightiq.feasible or not baseline.feasible:
        return None, None
    if freightiq.expected_cost is None or baseline.expected_cost is None:
        return None, None
    if baseline.expected_cost == 0:
        return None, None
    absolute = baseline.expected_cost - freightiq.expected_cost
    percentage = absolute / baseline.expected_cost * 100.0
    return absolute, percentage


def aggregate_cost_weighted_savings(comparable_costs: tuple[tuple[float, float], ...]) -> float | None:
    baseline_total = sum(b for b, _ in comparable_costs)
    optimized_total = sum(o for _, o in comparable_costs)
    if baseline_total == 0:
        return None
    return (baseline_total - optimized_total) / baseline_total * 100.0
