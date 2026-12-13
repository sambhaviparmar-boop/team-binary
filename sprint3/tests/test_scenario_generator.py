from datetime import date
from decimal import Decimal

import pytest

from sprint3.optimization.freight_forecasting.forecast_adapter import FrozenForecastAdapter
from sprint3.optimization.cost_and_uncertainty.scenario_generator import (
    calculate_discrete_expected_freight_rate,
    generate_joint_scenarios,
    generate_three_point_freight_scenarios,
)
from sprint3.optimization.cargo_request.schemas import (
    CongestionScenario,
    DependencePolicy,
    Provenance,
    DataStatus,
)


def _prov():
    return Provenance("synthetic test", DataStatus.ASSUMED)


def test_three_point_weights_expected_value_and_order():
    forecast = FrozenForecastAdapter().predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 30
    )
    scenarios = generate_three_point_freight_scenarios(forecast)
    assert [float(s.probability_weight) for s in scenarios] == [0.30, 0.40, 0.30]
    expected = calculate_discrete_expected_freight_rate(scenarios)
    hand = (
        Decimal("0.30") * forecast.q10_calibrated
        + Decimal("0.40") * forecast.q50
        + Decimal("0.30") * forecast.q90_calibrated
    )
    assert expected == hand


def test_invalid_and_zero_probability_joint_sets():
    forecast = FrozenForecastAdapter().predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 30
    )
    freight = generate_three_point_freight_scenarios(forecast)
    congestion = (
        CongestionScenario("normal", "Paradip", 0, 0.7, _prov(), "synthetic_test", "synthetic"),
        CongestionScenario("severe", "Paradip", 5, 0.3, _prov(), "synthetic_test", "synthetic"),
    )
    joints = generate_joint_scenarios(
        freight, congestion, dependence_policy=DependencePolicy.INDEPENDENCE
    )
    assert len(joints) == 6
    assert abs(sum(j.probability_weight for j in joints) - 1.0) < 1e-9
    with pytest.raises(ValueError, match="sum"):
        generate_joint_scenarios(
            freight,
            (
                CongestionScenario("bad", "Paradip", 5, 0.2, _prov(), "synthetic_test", "synthetic"),
            ),
            dependence_policy=DependencePolicy.INDEPENDENCE,
        )


def test_supplied_joint_marginals_must_match():
    forecast = FrozenForecastAdapter().predict_distribution(
        "AUS-HYD-PRD", "Panamax", "coking_coal", date(2025, 9, 1), 30
    )
    freight = generate_three_point_freight_scenarios(forecast)
    congestion = (
        CongestionScenario("normal", "Paradip", 0, 0.7, _prov(), "synthetic_test", "synthetic"),
        CongestionScenario("severe", "Paradip", 5, 0.3, _prov(), "synthetic_test", "synthetic"),
    )
    first = freight[0]
    supplied = {}
    for freight_scenario in freight:
        for congestion_scenario in congestion:
            key = f"{freight_scenario.scenario_id}|{congestion_scenario.scenario_id}"
            supplied[key] = (
                freight_scenario.probability_weight
                * congestion_scenario.probability_weight
            )
    supplied[f"{first.scenario_id}|normal"] += 0.01
    supplied[f"{first.scenario_id}|severe"] -= 0.01
    with pytest.raises(ValueError, match="marginals"):
        generate_joint_scenarios(
            freight,
            congestion,
            dependence_policy=DependencePolicy.SUPPLIED_JOINT,
            supplied_joint_probabilities=supplied,
        )
