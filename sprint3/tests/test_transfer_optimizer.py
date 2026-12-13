from dataclasses import replace
from datetime import timedelta

import pytest

from sprint3.optimization.cargo_request.schemas import FeasibilityStatus, HandlingMode
from sprint3.optimization.transportation_alternatives.transfer_optimizer import (
    LighterageRequest,
    TransshipmentRequest,
    evaluate_lighterage,
    evaluate_transshipment,
)
from sprint3.tests.transfer_fixtures import (
    EVALUATION_DATE,
    cargo,
    leg_costs,
    lighterage_service,
    make_lighterage_evaluation,
    port,
    rate,
    shipping_leg,
    transshipment_service,
    transshipment_plan,
    vessel,
    waiting_decision,
)


def test_lighterage_uses_linear_intake_and_preserves_delivery_legs():
    evaluation = make_lighterage_evaluation()
    decision = evaluation.decision
    expected_intake = 65_000 * (7.8 - 7.0) / (14.0 - 7.0)
    assert evaluation.status is FeasibilityStatus.FEASIBLE
    assert decision.retained_quantity_wmt == pytest.approx(expected_intake)
    assert decision.lightered_quantity_wmt == pytest.approx(10_000 - expected_intake)
    assert decision.post_lighterage_draft_m == pytest.approx(7.8)
    assert sum(leg.cargo_quantity_tonnes for leg in evaluation.legs) == pytest.approx(
        10_000
    )
    assert evaluation.cost_breakdown.total_amount > 0


def test_lighterage_rejects_tide_decision_with_mismatched_leg_eta():
    base = make_lighterage_evaluation()
    mother_leg, lightered_leg = base.legs
    slot = mother_leg.destination_tide_slot
    assert slot is not None
    waits = (
        waiting_decision(
            mother_leg.vessel,
            cargo(base.decision.retained_quantity_wmt),
            selected_slot=slot,
            estimated_arrival_at=mother_leg.arrival_at + timedelta(minutes=1),
        ),
        waiting_decision(
            lightered_leg.vessel,
            cargo(base.decision.lightered_quantity_wmt),
            selected_slot=slot,
        ),
    )
    result = evaluate_lighterage(
        LighterageRequest(
            cargo=cargo(),
            loading_port=mother_leg.origin,
            destination_port=mother_leg.destination,
            mother_leg=mother_leg,
            lightered_cargo_leg=lightered_leg,
            service=lighterage_service(),
            allowable_draft_m=7.8,
            evaluation_date=EVALUATION_DATE,
            validation_mode="development",
            currency="USD",
            waiting_decisions=waits,
        )
    )

    assert result.status is FeasibilityStatus.UNSUPPORTED
    assert any("ETA does not match" in reason for reason in result.reasons)


def test_lighterage_capacity_shortage_is_unsupported_not_silently_batched():
    service = lighterage_service(capacity=1_000)
    evaluation = make_lighterage_evaluation(service=service)
    assert evaluation.status is FeasibilityStatus.UNSUPPORTED
    assert "multiple transfer operations" in evaluation.reasons[0]


def test_lighterage_missing_throughput_blocks_duration_and_cost():
    evaluation = make_lighterage_evaluation(
        service=lighterage_service(throughput=None)
    )
    assert evaluation.status is FeasibilityStatus.INSUFFICIENT_DATA
    assert "throughput_tonnes_per_day" in evaluation.reasons[0]


def test_lighterage_service_unavailability_and_commodity_permissions_are_enforced():
    unavailable = make_lighterage_evaluation(
        service=lighterage_service(available=False)
    )
    assert unavailable.status is FeasibilityStatus.INFEASIBLE
    forbidden = make_lighterage_evaluation(
        service=replace(
            lighterage_service(),
            allowed_commodities=frozenset({"iron_ore"}),
        )
    )
    assert forbidden.status is FeasibilityStatus.INFEASIBLE
    assert "commodity" in forbidden.reasons[0]


def test_lighterage_loss_is_explicit_and_prevents_full_delivery():
    evaluation = make_lighterage_evaluation(loss_percent=1.0)
    decision = evaluation.decision
    assert evaluation.status is FeasibilityStatus.INFEASIBLE
    assert decision.loaded_quantity_wmt == pytest.approx(
        decision.retained_quantity_wmt + decision.lightered_quantity_wmt
    )
    assert decision.loaded_quantity_wmt == pytest.approx(
        decision.delivered_quantity_wmt + decision.loss_quantity_wmt
    )
    assert decision.loss_quantity_wmt > 0
    assert decision.delivered_quantity_wmt < decision.loaded_quantity_wmt


def test_lighterage_without_required_excess_is_not_used_as_a_fake_transfer():
    evaluation = make_lighterage_evaluation(cargo_quantity=5_000)
    assert evaluation.status is FeasibilityStatus.UNSUPPORTED
    assert "No excess cargo" in evaluation.reasons[0]


def test_lightered_cargo_requires_an_explicit_onward_destination_leg():
    evaluation = make_lighterage_evaluation(onward_destination=port("Dhamra"))
    assert evaluation.status is FeasibilityStatus.UNSUPPORTED
    assert "explicit onward leg" in evaluation.reasons[0]


def test_two_leg_transshipment_includes_transfer_storage_and_both_leg_costs():
    plan = transshipment_plan()
    assert plan.feasibility_status is FeasibilityStatus.FEASIBLE
    assert len(plan.legs) == 2
    assert plan.transshipment_decision.transfer_duration_hours == pytest.approx(54)
    assert plan.transshipment_decision.storage_duration_hours == 24
    assert {
        line.scope_id for line in plan.cost_breakdown.lines
    } >= {
        "leg:first-coastal-leg",
        "leg:second-coastal-leg",
        "transfer:synthetic-dhamra-transshipment",
    }


def test_transshipment_capacity_shortage_is_unsupported_without_hidden_voyages():
    selected_cargo = cargo()
    first = shipping_leg(
        "leg-a", vessel("Handymax"), port("Paradip"), port("Dhamra"), 10_000
    )
    second = shipping_leg(
        "leg-b",
        vessel("Supramax"),
        port("Dhamra"),
        port("Visakhapatnam"),
        10_000,
    )
    service = replace(
        transshipment_service(capacity=2_000),
        destination_port_id="synthetic-visakhapatnam",
    )
    result = evaluate_transshipment(
        TransshipmentRequest(
            cargo=selected_cargo,
            service=service,
            legs=(first, second),
            intermediate_port_id="synthetic-dhamra",
            evaluation_date=EVALUATION_DATE,
            validation_mode="development",
            currency="USD",
            storage_duration_hours=24,
        )
    )
    assert result.status is FeasibilityStatus.UNSUPPORTED
    assert "multiple transfer operations" in result.reasons[0]


def test_transshipment_loss_is_conserved_and_rejected_for_full_cargo_demand():
    plan = transshipment_plan(loss_percent=0.5)
    assert plan.feasibility_status is FeasibilityStatus.INFEASIBLE
    decision = plan.transshipment_decision
    assert decision.cargo_quantity_tonnes == pytest.approx(
        decision.delivered_quantity_tonnes + decision.loss_quantity_tonnes
    )
    assert decision.loss_quantity_tonnes == pytest.approx(50.0)


def test_transshipment_rejects_onward_departure_before_transfer_finishes():
    selected_cargo = cargo()
    first = shipping_leg(
        "leg-a", vessel("Handymax"), port("Paradip"), port("Dhamra"), 10_000
    )
    second = shipping_leg(
        "leg-b",
        vessel("Supramax"),
        port("Dhamra"),
        port("Visakhapatnam"),
        10_000,
    )
    service = replace(
        transshipment_service(),
        destination_port_id="synthetic-visakhapatnam",
    )
    result = evaluate_transshipment(
        TransshipmentRequest(
            cargo=selected_cargo,
            service=service,
            legs=(first, second),
            intermediate_port_id="synthetic-dhamra",
            evaluation_date=EVALUATION_DATE,
            validation_mode="development",
            currency="USD",
            storage_duration_hours=24,
        )
    )
    assert result.status is FeasibilityStatus.INFEASIBLE
    assert "before unloading" in result.reasons[0]


def test_storage_time_requires_an_explicit_storage_rate():
    plan = transshipment_plan()
    service = replace(
        plan.transfer_service,
        cost_parameters=(rate("transshipment", 3.0, "USD/WMT"),),
    )
    first, second = plan.legs
    result = evaluate_transshipment(
        TransshipmentRequest(
            cargo=plan.cargo,
            service=service,
            legs=(first, second),
            intermediate_port_id="synthetic-dhamra",
            evaluation_date=EVALUATION_DATE,
            validation_mode="development",
            currency="USD",
            storage_duration_hours=24,
        )
    )
    assert result.cost_breakdown is None
    assert "storage_cost" in result.cost_error


def test_lighterage_charges_for_transferred_wmt_and_fixed_call():
    with pytest.raises(ValueError, match="Unsupported cost unit"):
        rate("lighterage", 3.0, "USD/GRT")
    service = lighterage_service(cost_parameters=(
        rate("lighterage", 3.0, "USD/WMT"),
        rate("transfer", 150.0, "USD/call"),
    ))
    evaluation = make_lighterage_evaluation(service=service)
    lines = {line.cost_code: line for line in evaluation.cost_breakdown.lines
             if line.scope_id == f"transfer:{service.service_id}"}
    assert lines["lighterage"].amount == pytest.approx(3 * evaluation.decision.lightered_quantity_wmt)
    assert lines["transfer"].amount == 150


@pytest.mark.parametrize("case,reason", [
    ("missing", "cost_parameters"), ("expired", "not effective"),
    ("currency", "expected USD"), ("research", "not eligible"),
])
def test_lighterage_missing_or_ineligible_tariff_is_insufficient_data(case, reason):
    tariff = rate("lighterage", 3.0, "USD/WMT")
    if case == "expired":
        tariff = replace(tariff, provenance=replace(
            tariff.provenance, effective_to=EVALUATION_DATE - timedelta(days=1)
        ))
    if case == "currency":
        tariff = replace(tariff, currency="INR", unit_basis="INR/WMT")
    if case == "research":
        tariff = replace(tariff, verification_status="unverified")
    service = replace(lighterage_service(), cost_parameters=() if case == "missing" else (tariff,))
    evaluation = make_lighterage_evaluation(service=service)
    assert evaluation.status is FeasibilityStatus.INSUFFICIENT_DATA
    assert evaluation.cost_breakdown is None and reason in evaluation.cost_error
