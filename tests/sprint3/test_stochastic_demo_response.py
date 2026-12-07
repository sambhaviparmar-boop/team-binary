import json
import math

import pytest

from validation.sprint3 import explainable_optimization_demo


def test_stochastic_demo_exports_flat_reconciling_response(tmp_path, monkeypatch):
    demo_file = tmp_path / "validation" / "sprint3" / "demo.py"
    (tmp_path / "contracts" / "sprint3").mkdir(parents=True)
    reports = tmp_path / "reports" / "sprint3"
    reports.mkdir(parents=True)
    monkeypatch.setattr(explainable_optimization_demo, "__file__", str(demo_file))
    explainable_optimization_demo.main()
    response = json.loads((reports / "stochastic_recommendation.json").read_text())
    assert response["schema_version"] == "sprint3-recommendation-v1"
    assert "stochastic_recommendation" not in response
    assert response["oracle_verification"]["verified"]
    costs = {line["cost_code"]: line["amount"] for line in response["cost_breakdown"]}
    assert costs.pop("expected_total") == pytest.approx(response["expected_cost"])
    assert math.fsum(costs.values()) == pytest.approx(response["expected_cost"])
    assert costs["expected_freight"] < response["expected_cost"]
    scenarios = response["scenario_costs"]
    assert math.fsum(row["probability_weight"] for row in scenarios) == pytest.approx(1)
    assert math.fsum(row["probability_weight"] * row["total_cost"] for row in scenarios) == pytest.approx(response["expected_cost"])
    assert math.fsum(row["probability_weight"] * row["demurrage_cost"] for row in scenarios) == pytest.approx(costs["expected_demurrage"])
