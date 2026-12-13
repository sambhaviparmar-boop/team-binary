"""Synthetic, test-only direct-shipping candidates and cost schedules."""

from datetime import date
from pathlib import Path

from sprint3.optimization.reference_data.config import load_port_constraints, load_vessel_specs
from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility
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
from sprint3.optimization.optimization.solver import direct_candidate_id, prepare_direct_candidate_plans


FIXTURES = Path(__file__).parent / "fixtures"
EVALUATION_DATE = date(2026, 12, 5)


def load_vessel(vessel_class: str):
    return next(
        vessel
        for vessel in load_vessel_specs(FIXTURES / "vessel_specs.toml")
        if vessel.vessel_class == vessel_class
    )


def load_port(port_name: str):
    return next(
        port
        for port in load_port_constraints(FIXTURES / "port_berth_constraints.toml")
        if port.port_name == port_name
    )


def synthetic_cargo(
    quantity: float = 10_000,
    *,
    basis: WeightBasis = WeightBasis.WMT,
    moisture: float | None = 10.0,
) -> CargoRequest:
    return CargoRequest(
        request_id="synthetic-direct-cargo",
        quantity_tonnes=quantity,
        commodity="coking_coal",
        weight_basis=basis,
        moisture_percent=moisture,
    )


def synthetic_cost_input(
    freight_rate: float = 100.0,
    *,
    port_charge: float = 500.0,
    handling_rate: float = 2.0,
    waiting_rate: float = 10.0,
    demurrage_rate: float = 20.0,
    waiting_days: float = 2.0,
    demurrage_days: float = 1.0,
    handling_basis: WeightBasis = WeightBasis.DMT,
    bunker_rate: float | None = None,
    bunker_included: bool | None = None,
    extra_costs: tuple[CostParameters, ...] = (),
) -> CandidateCostInput:
    provenance = Provenance(
        "synthetic deterministic test schedule",
        DataStatus.ASSUMED,
        effective_from=date(2026, 1, 1),
        effective_to=date(2027, 12, 31),
    )

    def charge(
        code: str,
        amount: float,
        unit: str,
        *,
        basis: WeightBasis | None = None,
        included: bool | None = None,
    ) -> CostParameters:
        return CostParameters(
            cost_code=code,
            amount=amount,
            currency="USD",
            unit_basis=unit,
            provenance=provenance,
            verification_status="synthetic_test_only",
            source_tag="synthetic",
            quantity_basis=basis,
            included_in_freight=included,
        )

    charges = [
        charge("freight", freight_rate, "USD/DMT"),
        charge("port_charge", port_charge, "USD/call"),
        charge(
            "handling",
            handling_rate,
            "USD/tonne",
            basis=handling_basis,
        ),
        charge("waiting", waiting_rate, "USD/day"),
        charge("demurrage", demurrage_rate, "USD/day"),
    ]
    if bunker_rate is not None:
        if bunker_included is None:
            raise ValueError("Synthetic bunker tests must state freight inclusion.")
        charges.append(
            charge(
                "bunker",
                bunker_rate,
                "USD/voyage",
                included=bunker_included,
            )
        )
    charges.extend(extra_costs)
    return CandidateCostInput(
        charges=tuple(charges),
        waiting_days=waiting_days,
        demurrage_days=demurrage_days,
        additional_quantities={},
    )


def prepare_one_plan(
    *,
    vessel_class: str = "Panamax",
    port_name: str = "Paradip",
    cargo: CargoRequest | None = None,
    cost_input: CandidateCostInput | None = None,
    validation_mode: ValidationMode = ValidationMode.DEVELOPMENT,
):
    cargo = cargo or synthetic_cargo()
    vessel = load_vessel(vessel_class)
    port = load_port(port_name)
    feasibility = evaluate_candidate_feasibility(
        cargo,
        (vessel,),
        (port,),
        evaluation_date=EVALUATION_DATE,
        validation_mode=validation_mode,
    )[0]
    cost_inputs = (
        {direct_candidate_id(feasibility): cost_input}
        if cost_input is not None
        else {}
    )
    return prepare_direct_candidate_plans(
        cargo,
        (vessel,),
        (port,),
        cost_inputs,
        evaluation_date=EVALUATION_DATE,
        validation_mode=validation_mode,
    )[0]


def optimization_input(*plans, cargo: CargoRequest | None = None):
    selected_cargo = cargo or (plans[0].cargo if plans else synthetic_cargo())
    return DeterministicOptimizationInput(
        cargo=selected_cargo,
        candidate_plans=tuple(plans),
        evaluation_date=EVALUATION_DATE,
        validation_mode=ValidationMode.DEVELOPMENT,
        currency="USD",
    )


def expected_synthetic_cost(
    cargo: CargoRequest,
    schedule: CandidateCostInput,
) -> float:
    """Independent hand arithmetic used only to state test expectations."""
    dmt = (
        cargo.quantity_tonnes
        if cargo.weight_basis is WeightBasis.DMT
        else cargo.quantity_tonnes * (1 - cargo.moisture_percent / 100)
    )
    wmt = (
        cargo.quantity_tonnes
        if cargo.weight_basis is WeightBasis.WMT
        else cargo.quantity_tonnes / (1 - cargo.moisture_percent / 100)
    )
    total = 0.0
    for charge in schedule.charges:
        if charge.included_in_freight is True:
            continue
        denominator = charge.unit_basis.split("/")[1]
        if denominator == "DMT":
            quantity = dmt
        elif denominator == "WMT":
            quantity = wmt
        elif denominator == "tonne":
            quantity = dmt if charge.quantity_basis is WeightBasis.DMT else wmt
        elif denominator == "day":
            quantity = {
                "waiting": schedule.waiting_days,
                "demurrage": schedule.demurrage_days,
            }[charge.cost_code]
        else:
            quantity = 1
        total += charge.amount * quantity
    return total
