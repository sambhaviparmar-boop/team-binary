from dataclasses import replace
from datetime import date

from sprint3.optimization.reference_data.config import load_port_constraints, load_tide_windows, load_vessel_specs
from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
from sprint3.optimization.cargo_request.schemas import (
    CargoRequest,
    FeasibilityStatus,
    PortConstraint,
    WeightBasis,
)

from sprint3.tests.test_vessel_intake import vessel


FIXTURES = __import__("pathlib").Path(__file__).parent / "fixtures"
EVALUATION_DATE = date(2026, 12, 5)


def references():
    vessels = load_vessel_specs(FIXTURES / "vessel_specs.toml")
    ports = load_port_constraints(FIXTURES / "port_berth_constraints.toml")
    tides = load_tide_windows(FIXTURES / "tide_windows.toml")
    return vessels, ports, tides


def cargo(quantity=30000, commodity="coking_coal", basis=WeightBasis.WMT, moisture=None):
    return CargoRequest("constraint-test", quantity, commodity, basis, moisture)


def test_exact_limit_equality_is_feasible_and_provenance_is_retained():
    ship = vessel()
    port = load_port_constraints(FIXTURES / "port_berth_constraints.toml")[2]
    exact_berth = replace(
        port,
        port_id="synthetic-exact",
        max_draft_m=14,
        berth=replace(port.berth, max_loa_m=ship.loa_m, max_beam_m=ship.beam_m),
    )
    result = evaluate_candidate_feasibility(
        cargo(60000),
        (ship,),
        (exact_berth,),
        evaluation_date=EVALUATION_DATE,
    )[0]
    assert result.status is FeasibilityStatus.FEASIBLE
    assert result.rejection_reasons == ()
    assert next(c for c in result.constraints if c.constraint_name == "berth_loa").margin == 0
    assert result.constraints[0].data_provenance == ship.provenance.source_reference


def test_draft_capacity_loa_beam_and_dwt_violations_are_reported():
    vessels, ports, tides = references()
    cargo_request = cargo(40000)
    cape = next(v for v in vessels if v.vessel_class == "Capesize")
    vizag = next(p for p in ports if p.port_name == "Visakhapatnam")
    result = evaluate_candidate_feasibility(
        cargo_request, (cape,), (vizag,), evaluation_date=EVALUATION_DATE
    )[0]
    assert result.status is FeasibilityStatus.INFEASIBLE
    failed = {c.constraint_name for c in result.constraints if c.status is FeasibilityStatus.INFEASIBLE}
    assert {"berth_loa", "berth_beam"} <= failed
    assert all(c.rejection_reason for c in result.constraints if c.status is FeasibilityStatus.INFEASIBLE)

    panamax = next(v for v in vessels if v.vessel_class == "Panamax")
    haldia = next(p for p in ports if p.port_name == "Haldia")
    hresult = evaluate_candidate_feasibility(
        cargo_request,
        (panamax,),
        (haldia,),
        evaluation_date=EVALUATION_DATE,
        tide_windows=tides,
    )[0]
    assert hresult.status is FeasibilityStatus.INFEASIBLE
    capesize_haldia = evaluate_candidate_feasibility(
        cargo_request,
        (cape,),
        (haldia,),
        evaluation_date=EVALUATION_DATE,
        tide_windows=tides,
    )[0]
    assert any(
        check.constraint_name == "port_dwt"
        and check.status is FeasibilityStatus.INFEASIBLE
        for check in capesize_haldia.constraints
    )
    draft = next(c for c in hresult.constraints if c.constraint_name == "vessel_loaded_draft")
    assert "lighterage" in draft.rejection_reason
    assert draft.allowed_value == 8.0


def test_cargo_capacity_and_commodity_incompatibility_are_explicit():
    vessels, ports, _ = references()
    handy = next(v for v in vessels if v.vessel_class == "Handymax")
    paradip = next(p for p in ports if p.port_name == "Paradip")
    result = evaluate_candidate_feasibility(
        cargo(40000), (handy,), (paradip,), evaluation_date=EVALUATION_DATE
    )[0]
    assert result.status is FeasibilityStatus.INFEASIBLE
    assert next(c for c in result.constraints if c.constraint_name == "vessel_cargo_capacity").margin == -2000

    incompatible = replace(
        paradip,
        berth=replace(paradip.berth, allowed_commodities=frozenset({"thermal_coal"})),
    )
    result = evaluate_candidate_feasibility(
        cargo(), (handy,), (incompatible,), evaluation_date=EVALUATION_DATE
    )[0]
    assert next(c for c in result.constraints if c.constraint_name == "berth_commodity").status is FeasibilityStatus.INFEASIBLE


def test_missing_berth_tide_and_moisture_return_insufficient_data():
    vessels, ports, _ = references()
    panamax = next(v for v in vessels if v.vessel_class == "Panamax")
    haldia = next(p for p in ports if p.port_name == "Haldia")
    missing_berth = replace(haldia, berth=None, requires_tide_window=False)
    result = evaluate_candidate_feasibility(
        cargo(), (panamax,), (missing_berth,), evaluation_date=EVALUATION_DATE
    )[0]
    assert result.status is FeasibilityStatus.INSUFFICIENT_DATA
    assert any("berth" in reason for reason in result.rejection_reasons)

    no_tide = evaluate_candidate_feasibility(
        cargo(), (panamax,), (haldia,), evaluation_date=EVALUATION_DATE
    )[0]
    assert no_tide.status is FeasibilityStatus.INSUFFICIENT_DATA
    assert any("tide window" in reason for reason in no_tide.rejection_reasons)

    dry_basis_without_moisture = evaluate_candidate_feasibility(
        cargo(10000, basis=WeightBasis.DMT),
        (panamax,),
        (ports[1],),
        evaluation_date=EVALUATION_DATE,
    )[0]
    assert dry_basis_without_moisture.status is FeasibilityStatus.INSUFFICIENT_DATA


def test_research_records_are_unsupported_and_out_of_date_records_block():
    research_vessels = load_vessel_specs()
    research_ports = load_port_constraints()
    result = evaluate_candidate_feasibility(
        cargo(),
        (research_vessels[0],),
        (research_ports[0],),
        evaluation_date=EVALUATION_DATE,
    )[0]
    assert result.status is FeasibilityStatus.UNSUPPORTED

    vessels, ports, _ = references()
    expired = replace(
        ports[1],
        provenance=replace(ports[1].provenance, effective_to=date(2026, 12, 4)),
    )
    result = evaluate_candidate_feasibility(
        cargo(), (vessels[0],), (expired,), evaluation_date=EVALUATION_DATE
    )[0]
    assert result.status is FeasibilityStatus.INSUFFICIENT_DATA
    assert not any(
        check.constraint_name == "vessel_loaded_draft" for check in result.constraints
    )
