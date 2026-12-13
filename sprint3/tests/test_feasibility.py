from datetime import date
from pathlib import Path

from sprint3.optimization.reference_data.config import load_port_constraints, load_tide_windows, load_vessel_specs
from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.optimization.cargo_request.schemas import CargoRequest, FeasibilityStatus, WeightBasis


FIXTURES = Path(__file__).parent / "fixtures"


def test_candidate_enumeration_returns_feasible_and_rejected_combinations():
    vessels = load_vessel_specs(FIXTURES / "vessel_specs.toml")
    ports = load_port_constraints(FIXTURES / "port_berth_constraints.toml")
    tides = load_tide_windows(FIXTURES / "tide_windows.toml")
    cargo = CargoRequest(
        "demo-cargo",
        30000,
        "coking_coal",
        WeightBasis.WMT,
        moisture_percent=8.0,
    )
    results = evaluate_candidate_feasibility(
        cargo,
        vessels,
        ports,
        evaluation_date=date(2026, 12, 5),
        tide_windows=tides,
    )
    assert len(results) == len(vessels) * len(ports)
    assert any(result.status is FeasibilityStatus.FEASIBLE for result in results)
    assert any(result.status is FeasibilityStatus.INFEASIBLE for result in results)
    assert all(result.handling_mode.value == "direct" for result in results)
    assert all(
        result.status is not FeasibilityStatus.FEASIBLE or not result.rejection_reasons
        for result in results
    )


def test_zero_candidate_inputs_are_missing_data_not_empty_success():
    from sprint3.optimization.cargo_request.schemas import MissingRequiredDataError
    import pytest

    cargo = CargoRequest("empty", 1, "coal", WeightBasis.WMT)
    with pytest.raises(MissingRequiredDataError):
        evaluate_candidate_feasibility(
            cargo, (), (), evaluation_date=date(2026, 12, 5)
        )
