import pytest

from optimization.cost_calculator import calculate_scenario_demurrage


def test_demurrage_scenario_is_calculated_at_scenario_time():
    assert calculate_scenario_demurrage(8, 10, 20) == (0.0, 0.0)
    assert calculate_scenario_demurrage(12, 10, 20) == (2.0, 40.0)
    with pytest.raises(ValueError):
        calculate_scenario_demurrage(12, -1, 20)
