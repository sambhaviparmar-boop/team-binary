"""Transparent direct-shipping cost arithmetic and the future expected-cost API."""

import math
from dataclasses import replace
from decimal import Decimal
from typing import Mapping, Protocol

from sprint3.optimization.cargo_request.schemas import (
    CandidateCostInput,
    CargoRequest,
    CostBreakdown,
    CostLine,
    CostParameters,
    CalibratedForecast,
    ForecastInformedCostBreakdown,
    ForecastCostScenario,
    DataStatus,
    MissingRequiredDataError,
    Provenance,
    ShippingLeg,
    WeightBasis,
)


class ExpectedValuePolicyRequiredError(ValueError):
    """Raised when quantiles are supplied without an approved expected-value rule."""


class CostCalculator(Protocol):
    def calculate_expected_cost(
        self,
        *,
        cost_inputs: Mapping[str, object],
        policy_id: str,
    ) -> Mapping[str, object]: ...


class MissingCostDataError(ValueError):
    """Raised when a required charge or its explicit basis is absent."""

    def __init__(self, missing_fields: tuple[str, ...]) -> None:
        self.missing_fields = missing_fields
        super().__init__(f"Missing direct cost data: {', '.join(missing_fields)}")


_REQUIRED_DIRECT_CODES = frozenset(
    {"freight", "port_charge", "handling", "waiting", "demurrage"}
)
_SUPPORTED_DIRECT_CODES = _REQUIRED_DIRECT_CODES | frozenset(
    {"port_dues", "bunker", "vessel_hire", "voyage", "other"}
)


def _cargo_quantity(cargo: CargoRequest, basis: WeightBasis) -> float:
    from sprint3.optimization.physical_feasibility.vessel_intake import convert_quantity_basis

    return convert_quantity_basis(
        cargo.quantity_tonnes,
        from_basis=cargo.weight_basis,
        to_basis=basis,
        moisture_percent=cargo.moisture_percent,
    )


def calculate_direct_cost_breakdown(
    cargo: CargoRequest,
    cost_input: CandidateCostInput,
    *,
    currency: str = "USD",
) -> CostBreakdown:
    """Calculate direct cost only; required zero charges must be explicit inputs."""
    if not currency or len(currency) != 3 or not currency.isalpha():
        raise ValueError("currency must be a three-letter code.")

    charges: dict[str, CostParameters] = {}
    for charge in cost_input.charges:
        if charge.cost_code not in _SUPPORTED_DIRECT_CODES:
            raise ValueError(f"Unsupported direct cost code: {charge.cost_code}")
        if charge.cost_code in charges:
            raise ValueError(f"Duplicate direct cost code: {charge.cost_code}")
        if charge.currency != currency:
            raise ValueError(
                f"Cost {charge.cost_code} uses {charge.currency}; expected {currency}."
            )
        charges[charge.cost_code] = charge
    missing = tuple(sorted(_REQUIRED_DIRECT_CODES - charges.keys()))
    if missing:
        raise MissingCostDataError(missing)

    dmt = (
        cargo.quantity_tonnes
        if cargo.weight_basis is WeightBasis.DMT
        else _cargo_quantity(cargo, WeightBasis.DMT)
    )
    needs_wmt = any(
        charge.unit_basis.endswith("/WMT")
        or (
            charge.unit_basis.endswith("/tonne")
            and charge.quantity_basis is WeightBasis.WMT
        )
        for charge in cost_input.charges
    )
    wmt = (
        cargo.quantity_tonnes
        if cargo.weight_basis is WeightBasis.WMT
        else _cargo_quantity(cargo, WeightBasis.WMT)
        if needs_wmt
        else None
    )
    lines: list[CostLine] = []
    for charge in cost_input.charges:
        denominator = charge.unit_basis.split("/", maxsplit=1)[1]
        if charge.cost_code == "freight" and charge.unit_basis != f"{currency}/DMT":
            raise ValueError(
                f"Freight rates must use the explicit {currency}/DMT basis."
            )
        if charge.cost_code == "port_charge" and denominator not in {"call", "voyage"}:
            raise ValueError("port_charge must use a fixed per-call or per-voyage rate.")
        if charge.cost_code in {"waiting", "demurrage"} and denominator != "day":
            raise ValueError(f"{charge.cost_code} must use a per-day rate.")

        quantity_unit: str
        if denominator == "DMT":
            quantity, quantity_unit = dmt, "DMT"
        elif denominator == "WMT":
            if wmt is None:
                raise MissingRequiredDataError(("moisture_percent for WMT charge",))
            quantity, quantity_unit = wmt, "WMT"
        elif denominator == "tonne":
            basis = charge.quantity_basis
            if basis is None:
                raise MissingCostDataError(
                    (f"{charge.cost_code}.quantity_basis (WMT or DMT)",)
                )
            quantity = _cargo_quantity(cargo, basis)
            quantity_unit = basis.value
        elif denominator == "day":
            if charge.cost_code == "waiting":
                quantity = cost_input.waiting_days
            elif charge.cost_code == "demurrage":
                quantity = cost_input.demurrage_days
            elif charge.cost_code in cost_input.additional_quantities:
                quantity = cost_input.additional_quantities[charge.cost_code]
            else:
                raise MissingCostDataError(
                    (f"{charge.cost_code}.billable_days",)
                )
            quantity_unit = "day"
        elif denominator in {"call", "voyage"}:
            quantity, quantity_unit = 1.0, denominator
        else:
            raise ValueError(f"Unsupported direct cost unit: {charge.unit_basis}")

        if charge.cost_code == "other" and charge.included_in_freight is None:
            raise MissingCostDataError(
                ("other.included_in_freight (explicit true or false)",)
            )
        included = charge.included_in_freight is True
        amount = 0.0 if included else charge.amount * quantity
        if not math.isfinite(amount):
            raise ValueError(f"Calculated {charge.cost_code} cost is non-finite.")
        lines.append(
            CostLine(
                cost_code=charge.cost_code,
                quantity=quantity,
                quantity_unit=quantity_unit,
                unit_rate=charge.amount,
                rate_unit=charge.unit_basis,
                amount=amount,
                currency=currency,
                provenance=charge.provenance,
                source_tag=charge.source_tag,
                included_in_freight=included,
                verification_status=charge.verification_status,
            )
        )

    total = sum(line.amount for line in lines)
    return CostBreakdown(
        lines=tuple(lines),
        total_amount=total,
        currency=currency,
        original_quantity_tonnes=cargo.quantity_tonnes,
        original_quantity_basis=cargo.weight_basis,
        wet_quantity_tonnes=wmt,
        dry_quantity_tonnes=dmt,
        moisture_percent=cargo.moisture_percent,
    )


def calculate_scoped_cost_breakdown(
    cargo: CargoRequest,
    charges: tuple[CostParameters, ...],
    *,
    quantities: Mapping[str, float],
    currency: str = "USD",
    scope_id: str | None = None,
) -> CostBreakdown:
    """Calculate an explicitly scoped set of transfer, waiting, or leg charges."""
    if not currency or len(currency) != 3 or not currency.isalpha():
        raise ValueError("currency must be a three-letter currency code.")
    if not charges:
        raise MissingCostDataError(("explicit cost parameters",))

    codes: set[str] = set()
    lines: list[CostLine] = []
    dmt = (
        cargo.quantity_tonnes
        if cargo.weight_basis is WeightBasis.DMT
        else _cargo_quantity(cargo, WeightBasis.DMT)
    )
    needs_wmt = any(
        charge.unit_basis.endswith("/WMT")
        or (
            charge.unit_basis.endswith("/tonne")
            and charge.quantity_basis is WeightBasis.WMT
        )
        for charge in charges
    )
    wmt = (
        cargo.quantity_tonnes
        if cargo.weight_basis is WeightBasis.WMT
        else _cargo_quantity(cargo, WeightBasis.WMT)
        if needs_wmt
        else None
    )
    for charge in charges:
        if charge.cost_code in codes:
            raise ValueError(f"Duplicate scoped cost code: {charge.cost_code}")
        codes.add(charge.cost_code)
        if charge.currency != currency:
            raise ValueError(
                f"Cost {charge.cost_code} uses {charge.currency}; expected {currency}."
            )
        denominator = charge.unit_basis.split("/", maxsplit=1)[1]
        if denominator == "DMT":
            quantity, quantity_unit = dmt, "DMT"
        elif denominator == "WMT":
            if wmt is None:
                raise MissingRequiredDataError(("moisture_percent for WMT charge",))
            quantity, quantity_unit = wmt, "WMT"
        elif denominator == "tonne":
            if charge.quantity_basis is None:
                raise MissingCostDataError(
                    (f"{charge.cost_code}.quantity_basis (WMT or DMT)",)
                )
            quantity = (
                dmt
                if charge.quantity_basis is WeightBasis.DMT
                else wmt
            )
            if quantity is None:
                raise MissingRequiredDataError(("moisture_percent for WMT charge",))
            quantity_unit = charge.quantity_basis.value
        elif denominator in {"day", "call", "voyage"}:
            if charge.cost_code not in quantities:
                raise MissingCostDataError(
                    (f"{charge.cost_code}.quantity ({denominator})",)
                )
            quantity = quantities[charge.cost_code]
            if isinstance(quantity, bool) or not isinstance(quantity, (int, float)):
                raise ValueError(f"{charge.cost_code} quantity must be numeric.")
            if not math.isfinite(quantity) or quantity < 0:
                raise ValueError(f"{charge.cost_code} quantity must be finite and nonnegative.")
            quantity_unit = denominator
        else:
            raise ValueError(f"Unsupported scoped cost unit: {charge.unit_basis}")
        if charge.cost_code == "other" and charge.included_in_freight is None:
            raise MissingCostDataError(
                (f"{charge.cost_code}.included_in_freight (explicit true or false)",)
            )
        included = charge.included_in_freight is True
        amount = 0.0 if included else charge.amount * quantity
        if not math.isfinite(amount):
            raise ValueError(f"Calculated {charge.cost_code} cost is non-finite.")
        lines.append(
            CostLine(
                cost_code=charge.cost_code,
                quantity=float(quantity),
                quantity_unit=quantity_unit,
                unit_rate=charge.amount,
                rate_unit=charge.unit_basis,
                amount=amount,
                currency=currency,
                provenance=charge.provenance,
                source_tag=charge.source_tag,
                included_in_freight=included,
                scope_id=scope_id,
                verification_status=charge.verification_status,
            )
        )
    return CostBreakdown(
        lines=tuple(lines),
        total_amount=sum(line.amount for line in lines),
        currency=currency,
        original_quantity_tonnes=cargo.quantity_tonnes,
        original_quantity_basis=cargo.weight_basis,
        wet_quantity_tonnes=wmt,
        dry_quantity_tonnes=dmt,
        moisture_percent=cargo.moisture_percent,
    )


def calculate_shipping_leg_cost(
    cargo: CargoRequest,
    leg: ShippingLeg,
    *,
    currency: str = "USD",
) -> CostBreakdown:
    """Calculate one complete leg; tide waiting and demurrage are costed separately."""
    charges = {charge.cost_code: charge for charge in leg.cost_parameters}
    missing = tuple(sorted({"freight", "port_charge", "handling"} - charges.keys()))
    if missing:
        raise MissingCostDataError(tuple(f"leg:{leg.leg_id}.{code}" for code in missing))
    for charge in leg.cost_parameters:
        if charge.cost_code in {"waiting", "demurrage"}:
            raise ValueError(
                f"leg:{leg.leg_id} waiting/demurrage must be represented by an explicit tide decision."
            )
        if charge.cost_code == "freight" and charge.unit_basis != f"{currency}/DMT":
            raise ValueError(f"leg:{leg.leg_id} freight must use {currency}/DMT.")
        if charge.cost_code == "port_charge" and charge.unit_basis.split("/", 1)[1] not in {
            "call",
            "voyage",
        }:
            raise ValueError(f"leg:{leg.leg_id} port_charge must be per call or voyage.")
    return calculate_scoped_cost_breakdown(
        cargo,
        leg.cost_parameters,
        quantities=leg.cost_quantities or {},
        currency=currency,
        scope_id=f"leg:{leg.leg_id}",
    )


def combine_cost_breakdowns(
    cargo: CargoRequest,
    breakdowns: tuple[CostBreakdown, ...],
    *,
    currency: str = "USD",
) -> CostBreakdown:
    if any(item.currency != currency for item in breakdowns):
        raise ValueError("All component costs must use the requested currency.")
    lines = tuple(line for item in breakdowns for line in item.lines)
    if len({(line.cost_code, line.scope_id) for line in lines}) != len(lines):
        raise ValueError("Cost code/scope pairs must be unique in the aggregate.")
    dmt = (
        cargo.quantity_tonnes
        if cargo.weight_basis is WeightBasis.DMT
        else _cargo_quantity(cargo, WeightBasis.DMT)
    )
    needs_wmt = any(
        line.quantity_unit == "WMT" for line in lines
    )
    wmt = (
        cargo.quantity_tonnes
        if cargo.weight_basis is WeightBasis.WMT
        else _cargo_quantity(cargo, WeightBasis.WMT)
        if needs_wmt
        else None
    )
    return CostBreakdown(
        lines=lines,
        total_amount=sum(line.amount for line in lines),
        currency=currency,
        original_quantity_tonnes=cargo.quantity_tonnes,
        original_quantity_basis=cargo.weight_basis,
        wet_quantity_tonnes=wmt,
        dry_quantity_tonnes=dmt,
        moisture_percent=cargo.moisture_percent,
    )


def require_expected_value_policy(policy_id: str | None) -> str:
    if policy_id is None or not policy_id.strip():
        raise ExpectedValuePolicyRequiredError(
            "An approved expected-value policy is required; Q10/Q50/Q90 are not probabilities."
        )
    return policy_id


def calculate_forecast_informed_cost_scenarios(
    cargo: CargoRequest,
    forecast: CalibratedForecast,
    non_freight_breakdown: CostBreakdown,
    *,
    currency: str = "USD",
) -> ForecastInformedCostBreakdown:
    """Replace synthetic freight lines with Q10/Q50/Q90 frozen-model rates."""
    if forecast.rate_unit != "USD/DMT" or forecast.currency != "USD":
        raise ValueError("Forecast freight must use USD/DMT.")
    if currency != "USD" or non_freight_breakdown.currency != "USD":
        raise ValueError("Phase 6 forecast cost integration requires USD.")
    dmt = (
        cargo.quantity_tonnes
        if cargo.weight_basis is WeightBasis.DMT
        else _cargo_quantity(cargo, WeightBasis.DMT)
    )
    if dmt <= 0:
        raise MissingRequiredDataError(("positive DMT cargo quantity",))

    non_freight_lines = tuple(
        line
        for line in non_freight_breakdown.lines
        if line.cost_code != "freight"
    )
    non_freight_total = sum(line.amount for line in non_freight_lines)
    provenance = Provenance(
        source_reference=(
            f"{forecast.observation_source}; {forecast.model_identifier}; "
            f"model_sha256={forecast.model_sha256}"
        ),
        data_status=DataStatus.ASSUMED,
    )
    breakdowns: list[CostBreakdown] = []
    scenarios: list[ForecastCostScenario] = []
    for name, rate in (
        ("q10", forecast.q10_calibrated),
        ("q50", forecast.q50),
        ("q90", forecast.q90_calibrated),
    ):
        freight_cost = Decimal(str(dmt)) * rate
        freight_amount = float(freight_cost)
        if not math.isfinite(freight_amount) or freight_amount < 0:
            raise ValueError("Calculated forecast freight cost is non-finite.")
        freight_line = CostLine(
            cost_code="freight",
            quantity=dmt,
            quantity_unit="DMT",
            unit_rate=float(rate),
            rate_unit="USD/DMT",
            amount=freight_amount,
            currency="USD",
            provenance=provenance,
            source_tag="synthetic",
            verification_status="synthetic_forecast",
            scope_id=f"forecast:{forecast.route_id}:{forecast.vessel_class}:{forecast.commodity}",
        )
        lines = tuple([*non_freight_lines, freight_line])
        total = sum(line.amount for line in lines)
        breakdown = CostBreakdown(
            lines=lines,
            total_amount=total,
            currency="USD",
            original_quantity_tonnes=cargo.quantity_tonnes,
            original_quantity_basis=cargo.weight_basis,
            wet_quantity_tonnes=(
                cargo.quantity_tonnes
                if cargo.weight_basis is WeightBasis.WMT
                else None
            ),
            dry_quantity_tonnes=dmt,
            moisture_percent=cargo.moisture_percent,
        )
        breakdowns.append(breakdown)
        scenarios.append(
            ForecastCostScenario(
                name=name,
                freight_rate_usd_per_dmt=rate,
                freight_cost_usd=freight_cost,
                non_freight_cost_usd=Decimal(str(non_freight_total)),
                total_cost_usd=Decimal(str(total)),
            )
        )
    return ForecastInformedCostBreakdown(
        forecast=forecast,
        dmt_quantity=dmt,
        scenarios=tuple(scenarios),
        selected_scenario_name="q50",
        cost_breakdown_by_scenario=tuple(breakdowns),
    )


def calculate_forecast_freight_cost(
    cargo: CargoRequest,
    forecast: CalibratedForecast,
    quantile: str = "q50",
) -> float:
    """Calculate one named frozen-forecast freight charge on DMT basis."""
    if quantile not in {"q10", "q50", "q90"}:
        raise ValueError("quantile must be q10, q50 or q90.")
    dmt = (
        cargo.quantity_tonnes
        if cargo.weight_basis is WeightBasis.DMT
        else _cargo_quantity(cargo, WeightBasis.DMT)
    )
    rate = {
        "q10": forecast.q10_calibrated,
        "q50": forecast.q50,
        "q90": forecast.q90_calibrated,
    }[quantile]
    return float(Decimal(str(dmt)) * rate)


def build_forecast_freight_charge(
    forecast: CalibratedForecast,
    *,
    quantile: str = "q50",
) -> CostParameters:
    """Build a provenance-bearing USD/DMT freight cost parameter."""
    if quantile not in {"q10", "q50", "q90"}:
        raise ValueError("quantile must be q10, q50 or q90.")
    rate = {
        "q10": forecast.q10_calibrated,
        "q50": forecast.q50,
        "q90": forecast.q90_calibrated,
    }[quantile]
    return CostParameters(
        cost_code="freight",
        amount=float(rate),
        currency="USD",
        unit_basis="USD/DMT",
        quantity_basis=WeightBasis.DMT,
        provenance=Provenance(
            source_reference=(
                f"{forecast.observation_source}; {forecast.model_identifier}; "
                f"model_sha256={forecast.model_sha256}"
            ),
            data_status=DataStatus.ASSUMED,
        ),
        verification_status=f"synthetic_forecast_{quantile}",
        source_tag="synthetic",
    )


def calculate_scenario_demurrage(
    counted_time_days: float,
    allowed_laytime_days: float,
    demurrage_rate: float,
    *,
    waiting_counts_toward_laytime: bool | None = None,
    waiting_days: float = 0.0,
    unloading_days: float = 0.0,
) -> tuple[float, float]:
    """Return scenario-specific (demurrage_days, demurrage_cost)."""
    for name, value in (
        ("counted_time_days", counted_time_days),
        ("allowed_laytime_days", allowed_laytime_days),
        ("demurrage_rate", demurrage_rate),
        ("waiting_days", waiting_days),
        ("unloading_days", unloading_days),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise ValueError(f"{name} must be numeric.")
        number = float(value)
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"{name} must be finite and nonnegative.")
    if waiting_counts_toward_laytime is not None and not isinstance(
        waiting_counts_toward_laytime, bool
    ):
        raise ValueError("waiting_counts_toward_laytime must be true, false or missing.")
    counted = float(counted_time_days)
    if waiting_counts_toward_laytime is False:
        counted = max(0.0, counted - float(waiting_days) - float(unloading_days))
    demurrage_days = max(0.0, counted - float(allowed_laytime_days))
    return demurrage_days, demurrage_days * float(demurrage_rate)


def replace_freight_charge_with_forecast(
    cost_input: CandidateCostInput,
    forecast: CalibratedForecast,
) -> CandidateCostInput:
    """Return a direct candidate cost input with exactly one Q50 forecast freight charge."""
    charges = tuple(
        charge
        for charge in cost_input.charges
        if charge.cost_code != "freight"
    )
    return replace(
        cost_input,
        charges=(*charges, build_forecast_freight_charge(forecast, quantile="q50")),
    )


def apply_forecast_freight_to_leg(
    leg: ShippingLeg,
    forecast: CalibratedForecast,
) -> ShippingLeg:
    """Replace a shipping leg's freight line with an explicit Q50 frozen forecast rate."""
    non_freight = tuple(
        charge
        for charge in leg.cost_parameters
        if charge.cost_code != "freight"
    )
    charge = build_forecast_freight_charge(forecast, quantile="q50")
    quantities = dict(leg.cost_quantities or {})
    return replace(
        leg,
        cost_parameters=(*non_freight, charge),
        cost_quantities=quantities,
    )
