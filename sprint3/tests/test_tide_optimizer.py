from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from sprint3.optimization.cargo_request.schemas import (
    ArrivalWindow,
    DraftLimitKind,
    FeasibilityStatus,
)
from sprint3.optimization.transportation_alternatives.tide_optimizer import TideOptimizationRequest, evaluate_tide_slots
from sprint3.tests.transfer_fixtures import (
    EVALUATION_DATE,
    TZ,
    cargo,
    port,
    rate,
    tide_slot,
    vessel,
    waiting_decision,
)


def _case_ids() -> set[str]:
    import tomllib

    path = Path(__file__).parent / "fixtures" / "phase5_cases.toml"
    with path.open("rb") as file:
        return {case["case_id"] for case in tomllib.load(file)["cases"]}


def test_synthetic_case_fixture_has_sixteen_named_cases():
    cases = _case_ids()
    assert len(cases) == 16
    assert "T01-haldia-neap-78m" in cases
    assert "T14-channel-depth-minus-ukc" in cases


def test_01_haldia_neap_waits_and_counts_demurrage_explicitly():
    decision = waiting_decision(vessel("Panamax"), cargo(7_000))
    assert decision.feasibility_status is FeasibilityStatus.FEASIBLE
    assert decision.waiting_hours == 2.0
    assert decision.entry_at == datetime(2026, 12, 5, 6, 0, tzinfo=TZ)
    assert decision.delivery_at == datetime(2026, 12, 5, 9, 0, tzinfo=TZ)
    # Two hours waiting at USD 24/day plus one hour of overrun at USD 240/day.
    assert decision.cost_breakdown.total_amount == pytest.approx(12.0)


def test_02_spring_slot_with_arrival_inside_window_has_no_waiting_cost():
    decision = waiting_decision(vessel("Panamax"), cargo(7_000), arrival_hour=7)
    assert decision.feasibility_status is FeasibilityStatus.FEASIBLE
    assert decision.waiting_hours == 0
    assert decision.cost_breakdown.total_amount == 0
    assert decision.cost_breakdown.lines == ()


def test_03_timezone_offset_must_match_named_zone():
    with pytest.raises(ValueError, match="offset does not match"):
        tide_slot(
            starts_at=datetime(2026, 12, 5, 0, 30, tzinfo=ZoneInfo("UTC")),
            ends_at=datetime(2026, 12, 5, 5, 30, tzinfo=ZoneInfo("UTC")),
        )


def test_04_arrival_outside_requested_interval_is_infeasible():
    decision = waiting_decision(vessel("Panamax"), cargo(7_000), arrival_hour=10)
    assert decision.feasibility_status is FeasibilityStatus.INFEASIBLE
    assert "outside" in decision.rejection_reasons[0]


def test_05_missing_tide_slot_is_not_defaulted():
    with pytest.raises(ValueError, match="explicitly sourced tide slot"):
        TideOptimizationRequest(
            cargo=cargo(1_000),
            vessel=vessel("Handymax"),
            port=port("Haldia"),
            arrival_window=ArrivalWindow(
                datetime(2026, 12, 5, 0, tzinfo=TZ),
                datetime(2026, 12, 5, 9, tzinfo=TZ),
                "Asia/Kolkata",
            ),
            estimated_arrival_at=datetime(2026, 12, 5, 4, tzinfo=TZ),
            tide_slots=(),
            evaluation_date=EVALUATION_DATE,
            validation_mode="development",
            delivery_deadline=datetime(2026, 12, 5, 12, tzinfo=ZoneInfo("UTC")),
            currency="USD",
            waiting_rate=None,
            demurrage_rate=None,
            laytime_hours=12,
            counted_hours_before_waiting=0,
            waiting_counts_toward_laytime=False,
        )


def test_06_expired_tide_record_is_insufficient_data():
    decision = waiting_decision(
        vessel("Panamax"),
        cargo(7_000),
        selected_slot=tide_slot(effective_to=EVALUATION_DATE.replace(day=4)),
    )
    assert decision.feasibility_status is FeasibilityStatus.INSUFFICIENT_DATA


def test_07_unknown_ukc_semantics_block_tide_draft():
    decision = waiting_decision(
        vessel("Panamax"), cargo(7_000), selected_slot=tide_slot(ukc_included=None)
    )
    assert decision.feasibility_status is FeasibilityStatus.INSUFFICIENT_DATA


def test_08_tide_height_is_not_allowable_draft():
    decision = waiting_decision(
        vessel("Panamax"),
        cargo(7_000),
        selected_slot=tide_slot(
            draft_limit_kind=DraftLimitKind.TIDE_HEIGHT,
            allowable_draft_m=1.5,
        ),
    )
    assert decision.feasibility_status is FeasibilityStatus.UNSUPPORTED


def test_09_vessel_transit_must_fit_tide_window():
    slot = tide_slot(
        ends_at=datetime(2026, 12, 5, 6, 30, tzinfo=TZ),
        transit_hours=1.0,
    )
    decision = waiting_decision(vessel("Panamax"), cargo(7_000), selected_slot=slot)
    assert decision.feasibility_status is FeasibilityStatus.INFEASIBLE
    assert "transit duration" in decision.rejection_reasons[0]


def test_10_delivery_deadline_covers_waiting_transit_and_handling():
    decision = waiting_decision(
        vessel("Panamax"),
        cargo(7_000),
        delivery_deadline=datetime(2026, 12, 5, 8, 30, tzinfo=TZ),
    )
    assert decision.feasibility_status is FeasibilityStatus.INFEASIBLE
    assert "deadline" in decision.rejection_reasons[0]


def test_11_missing_waiting_rate_is_cost_blocked_not_free():
    decision = waiting_decision(
        vessel("Panamax"), cargo(7_000), waiting_rate=None
    )
    assert decision.feasibility_status is FeasibilityStatus.FEASIBLE
    assert decision.cost_breakdown is None
    assert "waiting rate is missing" in decision.cost_error


def test_12_waiting_excluded_from_laytime_does_not_create_demurrage():
    decision = waiting_decision(
        vessel("Panamax"),
        cargo(7_000),
        laytime_hours=0.5,
        waiting_counts_toward_laytime=False,
    )
    assert decision.cost_breakdown.total_amount == pytest.approx(2.0)
    assert [line.cost_code for line in decision.cost_breakdown.lines] == ["waiting"]


def test_13_missing_contract_counting_policy_does_not_assume_zero_demurrage():
    selected_vessel = vessel("Panamax")
    selected_cargo = cargo(7_000)
    decision = waiting_decision(
        selected_vessel,
        selected_cargo,
        laytime_hours=None,
    )
    assert decision.feasibility_status is FeasibilityStatus.FEASIBLE
    assert decision.cost_breakdown is None
    assert "Contractual laytime" in decision.cost_error


def test_14_channel_depth_is_reduced_by_explicit_ukc():
    slot = tide_slot(
        allowable_draft_m=None,
        draft_limit_kind=DraftLimitKind.CHANNEL_DEPTH,
        ukc_included=False,
        source_depth_m=9.0,
        required_ukc_m=1.2,
    )
    decision = waiting_decision(vessel("Panamax"), cargo(7_000), selected_slot=slot)
    assert decision.feasibility_status is FeasibilityStatus.FEASIBLE


def test_15_allowable_draft_excluding_ukc_is_not_used_without_adjustment():
    decision = waiting_decision(
        vessel("Panamax"),
        cargo(7_000),
        selected_slot=tide_slot(ukc_included=False),
    )
    assert decision.feasibility_status is FeasibilityStatus.INSUFFICIENT_DATA


def test_arrival_and_tide_timezone_must_be_named_consistently():
    with pytest.raises(ValueError, match="same IANA timezone"):
        TideOptimizationRequest(
            cargo=cargo(1_000),
            vessel=vessel("Handymax"),
            port=port("Haldia"),
            arrival_window=ArrivalWindow(
                datetime(2026, 12, 5, 0, tzinfo=ZoneInfo("UTC")),
                datetime(2026, 12, 5, 9, tzinfo=ZoneInfo("UTC")),
                "UTC",
            ),
            estimated_arrival_at=datetime(2026, 12, 5, 4, tzinfo=ZoneInfo("UTC")),
            tide_slots=(tide_slot(),),
            evaluation_date=EVALUATION_DATE,
            validation_mode="development",
            delivery_deadline=datetime(2026, 12, 5, 12, tzinfo=ZoneInfo("UTC")),
            currency="USD",
            waiting_rate=rate("waiting", 24, "USD/day"),
            demurrage_rate=rate("demurrage", 240, "USD/day"),
            laytime_hours=12,
            counted_hours_before_waiting=0,
            waiting_counts_toward_laytime=False,
        )
