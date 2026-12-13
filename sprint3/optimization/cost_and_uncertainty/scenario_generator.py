"""Approved stochastic freight and joint-scenario generation."""

from datetime import date, timedelta
from decimal import Decimal
import math
from typing import Mapping, Protocol, Sequence

from sprint3.optimization.cargo_request.schemas import (
    CongestionScenario,
    DependencePolicy,
    CalibratedForecast,
    ForecastQuantiles,
    FreightScenario,
    JointScenario,
    Provenance,
    DataStatus,
)


class ScenarioGenerator(Protocol):
    def generate(
        self,
        *,
        scenario_definition: Mapping[str, object],
        seed: int,
    ) -> Sequence[Mapping[str, object]]: ...


def validate_probability_weights(
    weights: Sequence[float],
    *,
    tolerance: float = 1e-9,
) -> None:
    if not weights:
        raise ValueError("Probability weight set is missing.")
    total = 0.0
    for weight in weights:
        if isinstance(weight, bool):
            raise ValueError("Probability weights must be finite numbers.")
        number = float(weight)
        if not math.isfinite(number) or number < 0:
            raise ValueError("Every probability weight must be finite and nonnegative.")
        if number > 1:
            raise ValueError("Probability weights must not exceed one.")
        total += number
    if not math.isclose(total, 1.0, rel_tol=0.0, abs_tol=tolerance):
        raise ValueError("Probability weights must sum to exactly one.")


def generate_three_point_freight_scenarios(
    forecast: CalibratedForecast,
) -> tuple[FreightScenario, ...]:
    if not isinstance(forecast, CalibratedForecast):
        raise ValueError("forecast must provide the calibrated forecast contract.")
    if forecast.rate_unit != "USD/DMT" or forecast.currency != "USD":
        raise ValueError("Freight scenarios require compatible USD/DMT forecast units.")
    quantiles = (forecast.q10_calibrated, forecast.q50, forecast.q90_calibrated)
    if any(not isinstance(rate, Decimal) for rate in quantiles):
        raise ValueError("Forecast quantiles must be Decimal values.")
    ForecastQuantiles(*quantiles)
    if (
        type(forecast.as_of_date) is not date
        or type(forecast.target_date) is not date
        or type(forecast.horizon_days) is not int
        or forecast.horizon_days not in (30, 60)
        or forecast.target_date != forecast.as_of_date + timedelta(days=forecast.horizon_days)
    ):
        raise ValueError("Forecast dates and horizon are inconsistent.")
    if any(not isinstance(value, str) or not value.strip() for value in (
        forecast.route_id, forecast.vessel_class, forecast.commodity,
        forecast.observation_source, forecast.model_identifier,
    )):
        raise ValueError("Forecast scenario and provenance fields are required.")
    digest = forecast.model_sha256
    if not isinstance(digest, str) or len(digest) != 64 or any(
        char not in "0123456789abcdef" for char in digest
    ):
        raise ValueError("Forecast model SHA-256 is invalid.")
    values = (
        ("q10", forecast.q10_calibrated),
        ("q50", forecast.q50),
        ("q90", forecast.q90_calibrated),
    )
    weights = (0.30, 0.40, 0.30)
    validate_probability_weights(list(weights))
    provenance = Provenance(
        source_reference=(
            f"{forecast.observation_source}; {forecast.model_identifier}; "
            f"model_sha256={forecast.model_sha256}"
        ),
        data_status=DataStatus.ASSUMED,
    )
    return tuple(
        FreightScenario(
            scenario_id=f"{forecast.route_id}:{forecast.vessel_class}:{forecast.commodity}:{forecast.target_date.isoformat()}:{quantile}",
            quantile_id=quantile,
            freight_rate=rate,
            probability_weight=weight,
            forecast=forecast,
            currency="USD",
            rate_unit="USD/DMT",
            provenance=provenance,
            verification_status="synthetic_forecast",
            source_tag="synthetic",
            route_id=forecast.route_id,
            vessel_class=forecast.vessel_class,
            commodity=forecast.commodity,
            as_of_date=forecast.as_of_date,
            target_date=forecast.target_date,
        )
        for (quantile, rate), weight in zip(values, weights, strict=True)
    )


def generate_freight_scenarios(
    forecast: CalibratedForecast,
) -> tuple[FreightScenario, ...]:
    return generate_three_point_freight_scenarios(forecast)


def calculate_discrete_expected_freight_rate(
    scenarios: Sequence[FreightScenario],
) -> Decimal:
    validate_probability_weights([scenario.probability_weight for scenario in scenarios])
    if not scenarios:
        raise ValueError("Freight scenarios are missing.")
    units = {(scenario.currency, scenario.rate_unit) for scenario in scenarios}
    if len(units) != 1:
        raise ValueError("Freight scenarios use incompatible currency or cargo basis.")
    ordered = tuple(
        scenario.freight_rate
        for scenario in sorted(
            scenarios,
            key=lambda item: {"q10": 0, "q50": 1, "q90": 2}[item.quantile_id],
        )
    )
    if not ordered[0] <= ordered[1] <= ordered[2]:
        raise ValueError("Freight scenarios must remain q10 <= q50 <= q90.")
    expected = sum(
        Decimal(str(scenario.probability_weight)) * scenario.freight_rate
        for scenario in scenarios
    )
    if not expected.is_finite() or expected <= 0:
        raise ValueError("Discrete expected freight rate must be finite and positive.")
    return expected


def validate_congestion_scenario_set(
    scenarios: Sequence[CongestionScenario],
) -> None:
    if not scenarios:
        raise ValueError("Congestion scenario set is missing.")
    weights: dict[tuple[str, str | None], list[float]] = {}
    ids: set[str] = set()
    for scenario in scenarios:
        if scenario.scenario_id in ids:
            raise ValueError(f"Duplicate congestion scenario identifier: {scenario.scenario_id}")
        ids.add(scenario.scenario_id)
        if scenario.wait_days < 0 or not math.isfinite(scenario.wait_days):
            raise ValueError("Congestion waiting duration must be finite and nonnegative.")
        if scenario.probability_weight is None:
            raise ValueError("Every congestion scenario requires a probability weight.")
        key = (scenario.port_id, scenario.berth_id)
        weights.setdefault(key, []).append(scenario.probability_weight)
    for (port_id, berth_id), values in weights.items():
        validate_probability_weights(values)
        if any(
            scenario.applicable_from is not None
            and scenario.applicable_to is not None
            and scenario.applicable_to < scenario.applicable_from
            for scenario in scenarios
            if scenario.port_id == port_id and scenario.berth_id == berth_id
        ):
            raise ValueError("Congestion applicable dates are contradictory.")


def generate_joint_scenarios(
    freight_scenarios: Sequence[FreightScenario],
    congestion_scenarios: Sequence[CongestionScenario],
    *,
    dependence_policy: DependencePolicy | str = DependencePolicy.INDEPENDENCE,
    supplied_joint_probabilities: Mapping[str, float] | None = None,
    provenance_reference: str = "synthetic development dependence policy",
) -> tuple[JointScenario, ...]:
    if not freight_scenarios:
        raise ValueError("Freight scenario set is missing.")
    validate_probability_weights(
        [scenario.probability_weight for scenario in freight_scenarios]
    )
    if congestion_scenarios:
        validate_congestion_scenario_set(congestion_scenarios)
    if not isinstance(dependence_policy, DependencePolicy):
        try:
            dependence_policy = DependencePolicy(dependence_policy)
        except (TypeError, ValueError) as error:
            raise ValueError("Unknown dependence policy.") from error
    if dependence_policy is DependencePolicy.UNSPECIFIED:
        raise ValueError(
            "Unspecified dependence policy is not permitted for joint scenario generation."
        )

    joint: list[JointScenario] = []
    if supplied_joint_probabilities is not None:
        if dependence_policy is not DependencePolicy.SUPPLIED_JOINT:
            raise ValueError("Supplied probabilities require supplied_joint policy.")
    if dependence_policy is DependencePolicy.INDEPENDENCE:
        if supplied_joint_probabilities is not None:
            raise ValueError("Independence policy cannot accept a supplied joint distribution.")
        for freight in freight_scenarios:
            for congestion in congestion_scenarios:
                joint.append(
                    JointScenario(
                        joint_scenario_id=f"{freight.scenario_id}:{congestion.scenario_id}",
                        freight_scenario=freight,
                        congestion_scenario=congestion,
                        probability_weight=freight.probability_weight * congestion.probability_weight,
                        dependence_policy=DependencePolicy.INDEPENDENCE,
                        provenance_reference=provenance_reference,
                    )
                )
    else:
        if supplied_joint_probabilities is None:
            raise ValueError("Supplied-joint policy requires supplied_joint_probabilities.")
        freight_by_id = {item.scenario_id: item for item in freight_scenarios}
        congestion_by_id = {item.scenario_id: item for item in congestion_scenarios}
        seen: set[str] = set()
        for key, weight in supplied_joint_probabilities.items():
            key_text = str(key)
            if key_text in seen:
                raise ValueError(f"Duplicate supplied joint probability: {key_text}")
            seen.add(key_text)
            matched = None
            for freight_id, freight in freight_by_id.items():
                for congestion_id, congestion in congestion_by_id.items():
                    if key_text in {
                        f"{freight_id}|{congestion_id}",
                        f"{freight_id}:{congestion_id}",
                    }:
                        matched = (freight, congestion)
                        break
                if matched is not None:
                    break
            if matched is None:
                raise ValueError(f"Unknown freight/congestion pair: {key_text}")
            freight, congestion = matched
            joint.append(
                JointScenario(
                    joint_scenario_id=key,
                    freight_scenario=freight,
                    congestion_scenario=congestion,
                    probability_weight=float(weight),
                    dependence_policy=DependencePolicy.SUPPLIED_JOINT,
                    provenance_reference=provenance_reference,
                    supplied_joint_distribution=True,
                )
            )
    validate_probability_weights([item.probability_weight for item in joint])
    if supplied_joint_probabilities is not None:
        freight_marginals: dict[str, float] = {}
        congestion_marginals: dict[str, float] = {}
        for item in joint:
            freight_marginals[item.freight_scenario.scenario_id] = (
                freight_marginals.get(item.freight_scenario.scenario_id, 0.0)
                + item.probability_weight
            )
            congestion_id = item.congestion_scenario.scenario_id
            congestion_marginals[congestion_id] = (
                congestion_marginals.get(congestion_id, 0.0)
                + item.probability_weight
            )
        for freight in freight_scenarios:
            if not math.isclose(
                freight_marginals.get(freight.scenario_id, 0.0),
                freight.probability_weight,
                rel_tol=0.0,
                abs_tol=1e-9,
            ):
                raise ValueError("Supplied joint distribution does not match freight marginals.")
        for congestion in congestion_scenarios:
            if not math.isclose(
                congestion_marginals.get(congestion.scenario_id, 0.0),
                congestion.probability_weight,
                rel_tol=0.0,
                abs_tol=1e-9,
            ):
                raise ValueError("Supplied joint distribution does not match congestion marginals.")
    return tuple(joint)
