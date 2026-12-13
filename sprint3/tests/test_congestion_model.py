from datetime import date

import pytest

from sprint3.optimization.cargo_request.schemas import CongestionScenario, DataStatus, Provenance
from sprint3.optimization.cost_and_uncertainty.scenario_generator import validate_congestion_scenario_set


def test_congestion_dates_duplicate_wait_and_probability_validation():
    p = Provenance("synthetic", DataStatus.ASSUMED)
    normal = CongestionScenario(
        "normal", "Paradip", 0, 0.8, p, "synthetic_test", "synthetic",
        applicable_from=date(2025, 9, 1), applicable_to=date(2025, 12, 1),
    )
    severe = CongestionScenario(
        "severe", "Paradip", 6, 0.2, p, "synthetic_test", "synthetic",
        applicable_from=date(2025, 9, 1), applicable_to=date(2025, 12, 1),
    )
    validate_congestion_scenario_set((normal, severe))
    with pytest.raises(ValueError, match="Duplicate"):
        validate_congestion_scenario_set((normal, normal))
