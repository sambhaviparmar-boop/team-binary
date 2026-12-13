from sprint3.optimization.supporting_modules.baseline import compare_costs


def test_comparison_oracle_hand_arithmetic():
    baseline = 125.0
    optimized = 100.0
    absolute = baseline - optimized
    percentage = absolute / baseline * 100
    assert absolute == 25.0
    assert percentage == 20.0
