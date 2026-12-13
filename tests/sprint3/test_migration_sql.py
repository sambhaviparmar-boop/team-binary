import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MIGRATION = (
    ROOT
    / "Data Collection"
    / "04_Database"
    / "sql"
    / "004_sprint3_optimization.sql"
)


def test_migration_is_additive_and_references_existing_entities():
    sql = " ".join(MIGRATION.read_text(encoding="utf-8").lower().split())
    required_tables = (
        "vessel_specs",
        "port_constraints",
        "tide_windows",
        "transfer_options",
        "cost_parameters",
        "congestion_scenarios",
        "forecast_distributions",
        "scenario_definitions",
        "optimization_runs",
        "optimization_results",
    )
    for table in required_tables:
        assert f"create table if not exists {table}" in sql
    assert "references data_sources" in sql
    assert "references ports" in sql
    assert "references berths" in sql
    assert "references trade_lanes" in sql
    assert "references forecast_distributions" in sql
    assert "feature_snapshot_sha256" in sql
    assert "input_provenance jsonb not null" in sql
    assert "tpc_tonnes_per_cm" in sql
    assert "commodity_permissions jsonb" in sql
    assert "scenario_type in ('stochastic', 'acceptance', 'baseline', 'stress')" in sql
    assert "booking_offset_days smallint" in sql
    assert "runner_up jsonb" in sql
    assert not re.search(r"\b(drop|truncate)\b", sql)
