from dataclasses import replace
import pytest
from sprint3_demo import demo_adapter as demo


def test_direct_savings_use_same_vessel_specific_rates_as_optimizer():
    inputs = next(p for p in demo.PRESETS.values() if p.mode == "Deterministic")
    result = demo.run(replace(inputs, spot=52.0))
    revised = demo.run(replace(inputs, spot=150.0))
    rows = {r["Plan"]: r for r in result["baselines"]}
    # Independent 9,200 DMT calculation: Panamax 112 vs Supramax 98 USD/DMT,
    # plus identical handling, port, waiting and demurrage charges.
    panamax = 9200 * 112 + 9200 * 2 + 500 + 15 + 10
    supramax = 9200 * 98 + 9200 * 2 + 500 + 15 + 10
    assert result["objective"] == supramax
    for key in ("B0", "B1"):
        assert rows[key]["Complete cost (USD)"] == panamax
        assert rows[key]["Savings (USD)"] == panamax - supramax
        assert rows[key]["Savings (%)"] == pytest.approx((panamax-supramax)/panamax*100)
    assert revised["baselines"] == result["baselines"]


def test_replay_preserves_recorded_availability_and_research_status():
    catalog = demo.published_catalog("published_database")
    eligible = [item for item in catalog if item["eligible"]]
    assert eligible, "No authentic same-day eligible research publication is configured"
    selected = max(eligible, key=lambda item: item["origin"])
    result = demo.published_replay("Panamax", selected["origin"])
    assert result["planning_as_of"] == selected["available_at"].isoformat()
    assert result["publication_origin"] == selected["origin"].isoformat()
    assert result["classification"] == "RESEARCH_ONLY_UNAPPROVED_SIMULATION"
    assert result["oracle"]["verified"]
