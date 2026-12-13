from decimal import Decimal
from pathlib import Path

import pytest

from sprint3.optimization.reference_data.config import load_config, require_usable_config, records_as_mappings
from sprint3.optimization.cargo_request.schemas import ConfigurationError, DataStatus


ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "sprint3" / "config"


def test_empty_tide_template_loads_only_with_explicit_template_opt_in():
    path = CONFIG_DIR / "tide_windows.toml"
    with pytest.raises(ConfigurationError, match="Template-only"):
        load_config(path)

    document = load_config(path, allow_template=True)
    assert document.data_status is DataStatus.TEMPLATE_ONLY
    assert document.records == ()


def test_research_configuration_cannot_be_used_as_verified_input():
    document = load_config(CONFIG_DIR / "vessel_specs.toml")
    with pytest.raises(ConfigurationError, match="not approved"):
        require_usable_config(document, allowed_statuses=frozenset({DataStatus.VERIFIED}))


def test_all_configurations_parse_and_record_provenance():
    for path in CONFIG_DIR.glob("*.toml"):
        document = load_config(path, allow_template=True)
        for record in records_as_mappings(document):
            assert record["source_reference"].strip()
            assert DataStatus(record["data_status"])


def test_quantile_weights_sum_to_one_and_scenarios_remain_unrun():
    weights = load_config(CONFIG_DIR / "stochastic_scenario_weights.toml")
    total = sum(Decimal(str(record["probability_weight"])) for record in weights.records)
    assert total == Decimal("1.0")

    scenarios = load_config(CONFIG_DIR / "acceptance_scenarios.toml")
    assert [record["scenario_id"] for record in scenarios.records] == [
        f"S{index}" for index in range(1, 11)
    ]
    assert all(record["execution_status"] == "not_run" for record in scenarios.records)
    assert all("passed" not in record for record in scenarios.records)


def test_single_congestion_stress_input_is_not_mistaken_for_a_complete_distribution():
    document = load_config(CONFIG_DIR / "congestion_scenarios.toml")
    assert len(document.records) == 1
    assert document.records[0]["scenario_set_complete"] is False
    assert document.records[0]["probability_weight"] == 0.15


def test_configuration_rejects_missing_provenance(tmp_path):
    path = tmp_path / "invalid.toml"
    path.write_text(
        'schema_version = 1\n'
        'data_status = "verified"\n'
        'records = [{ data_status = "verified" }]\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError, match="source_reference"):
        load_config(path)
