"""Small fixtures for policy and dedicated checks on the supplied snapshots."""

import csv
import hashlib
import tomllib

import pytest

from sprint3.optimization.reference_data.data_loader import ResearchDatasetLoader
from sprint3.optimization.supporting_modules.research_datasets import (
    CONFIG, RAW, derive_vessel_class, normalize_type, process_demurrage,
    process_vessels, valid_imo, vessel_ranges,
)
from sprint3.optimization.cargo_request.schemas import ValidationMode


def rules():
    return tomllib.loads((CONFIG / "research" / "screening.toml").read_text())


def write_source(path, fields, records):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


def test_vessel_normalization_imo_and_class_boundaries():
    assert normalize_type(" Self-Discharging BULK Carrier ") == "self discharging bulk carrier"
    assert valid_imo("9074729")
    assert not valid_imo("9074728")
    assert not valid_imo("IMO9074729")
    ranges = vessel_ranges()
    assert derive_vessel_class(50_000, ranges).startswith("Supramax/Handymax")
    assert derive_vessel_class(60_000, ranges) == "Panamax"
    assert derive_vessel_class(80_000, ranges) == "Panamax"
    assert derive_vessel_class(90_000, ranges) == "outside_supported_ranges"
    assert derive_vessel_class(200_000, ranges) == "Capesize"
    assert derive_vessel_class(None, ranges) == "missing_dwt"


def test_vessel_screening_and_research_loader(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    row = dict(imo="9074729", ship_name="Sample", ship_type="Bulk Carrier", deadweight="50000",
               length="182", length_m="182", beam="32", beam_m="32",
               ship_draught="12", year_built="2010", last_observation="2025-01-01",
               local_source_length="fixture-source")
    rows = [
        row,
        dict(row, imo="9074731", ship_type="Self Discharging Bulk Carrier", length="", beam="", ship_draught=""),
        dict(row, imo="9074743", ship_draught="17622", beam="1", length="17", year_built="2029"),
        dict(row, imo="9074755", ship_type="Bulk/Oil Carrier"),
        dict(row, imo="9074767"), dict(row, imo="9074767"),
    ]
    write_source(source / "vessels.csv", row, rows)
    audit = process_vessels(source, tmp_path, rules()["vessel"])
    assert (audit["bulk_records"], audit["cleaned"], audit["rejected"]) == (5, 2, 3)
    assert audit["exact_duplicates"] == 1
    for reason in ("ship_draught_outside_research_screen", "conflicting_beam_observations_or_units",
                   "conflicting_length_observations_or_units", "future_build_year", "duplicate_imo"):
        assert reason in audit["rejection_reasons"]
    loader = ResearchDatasetLoader(tmp_path, mode=ValidationMode.DEVELOPMENT)
    vessels = loader.load_vessels()
    assert "fixture-source" in vessels[0]["source_reference"]
    for vessel in vessels:
        assert vessel["light_draft_m"] == vessel["laden_draft_m"] == vessel["usable_cargo_capacity_tonnes"] == ""
        assert vessel["optimization_eligibility"] == "not_eligible"
    operational = ResearchDatasetLoader(tmp_path, mode=ValidationMode.OPERATIONAL)
    with pytest.raises(ValueError, match="operational"):
        operational.load_vessels()
    with pytest.raises(ValueError, match="operational"):
        operational.load_demurrage_rates()
    with pytest.raises(ValueError, match="separate output"):
        process_vessels(source, source, rules()["vessel"])


def test_demurrage_validation_derivation_and_determinism(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    row = dict(demurrage_id="DEM-0000000001", voyage_id="VOY-000000001",
               demurrage_hours="1", demurrage_usd="100", charter_party_type="coa",
               laycan_missed_flag="0", claim_dispute_probability="0.5")
    rows = [dict(row, demurrage_id=f"DEM-{n:010d}") for n in range(1, 8)]
    rows += [
        dict(row, demurrage_id="DEM-0000000008", demurrage_usd="10000"),
        dict(row, demurrage_id="DEM-0000000009", demurrage_hours="0", demurrage_usd="0"),
        dict(row, demurrage_id="DEM-0000000010", demurrage_hours="-2", demurrage_usd="inf",
             claim_dispute_probability="1.1", laycan_missed_flag="2", voyage_id="bad"),
        dict(row, demurrage_id="DEM-0000000011", demurrage_hours="0"),
        dict(row, demurrage_id="DEM-0000000012"), dict(row, demurrage_id="DEM-0000000012"),
    ]
    write_source(source / "demurrage_costs.csv", row, rows)
    audit = process_demurrage(source, tmp_path, rules()["demurrage"])
    assert audit["cleaned"] == 9 and audit["rejected"] == 4
    assert audit["summaries"][0]["outliers"] == 1
    assert audit["rejection_reasons"] == {
        "invalid_voyage_id": 1, "invalid_hours": 1, "invalid_cost": 1, "invalid_probability": 1,
        "invalid_laycan_flag": 1, "zero_hours_cost_mismatch": 1, "invalid_or_duplicate_demurrage_id": 2,
    }
    loader = ResearchDatasetLoader(tmp_path, mode=ValidationMode.DEVELOPMENT)
    derived = loader.load_demurrage_rates()
    assert float(derived[0]["implied_demurrage_usd_per_hour"]) == 100
    assert float(derived[0]["implied_demurrage_usd_per_day"]) == 2400
    assert derived[0]["source_reference"] == "demurrage_costs.csv"
    assert derived[-1]["outlier_flag"] == "True"
    with (tmp_path / "demurrage_costs_cleaned.csv").open(newline="") as stream:
        assert list(csv.DictReader(stream))[-1]["implied_demurrage_usd_per_day"] == ""
    previous = {path.name: path.read_bytes() for path in tmp_path.glob("*.csv")}
    assert process_demurrage(source, tmp_path, rules()["demurrage"]) == audit
    assert {path.name: path.read_bytes() for path in tmp_path.glob("*.csv")} == previous


def test_supplied_snapshots_end_to_end(tmp_path):
    expected = {
        "vessels.csv": (68337, 91, "790d7a0fd2bc76586107bf2f706c3c032e1c523d9cb796407e5a1f46dde2ff95"),
        "demurrage_costs.csv": (2500, 7, "d1815f0b36aec3f34a33cddd0181fe9a9124969d9422b1f7559fedd3a8967c77"),
    }
    config_before = {path: path.read_bytes() for path in CONFIG.glob("*.toml")}
    vessel = process_vessels(RAW, tmp_path, rules()["vessel"])
    demurrage = process_demurrage(RAW, tmp_path, rules()["demurrage"])
    for audit in (vessel, demurrage):
        manifest = audit["manifest"]
        name = manifest["original_filename"]
        assert (manifest["record_count"], manifest["column_count"], manifest["sha256"]) == expected[name]
        assert hashlib.sha256((RAW / name).read_bytes()).hexdigest() == expected[name][2]
        assert audit["exact_duplicates"] == 0
    assert vessel["unique_identifiers"] == 68337
    assert vessel["bulk_records"] == 11901
    assert list(vessel["raw_positive"].values()) == [3045, 3020, 3020, 2666]
    assert vessel["raw_all_positive"] == 2622
    assert vessel["operationally_eligible"] == 0
    assert demurrage["unique_voyages"] == demurrage["unique_identifiers"] == 2500
    assert sum(column["missing"] for column in demurrage["columns"].values()) == 0
    assert (demurrage["positive_hours"], demurrage["zero_hours"], demurrage["zero_hours_cost_mismatches"]) == (1823, 677, 0)
    stats = demurrage["summaries"][0]
    assert [round(stats[key]) for key in ("min", "median", "mean", "p95", "max")] == [21479, 84613, 96219, 192296, 276711]
    assert {path: path.read_bytes() for path in config_before} == config_before


def test_published_lighterage_components_are_not_solver_tariffs():
    from sprint3.optimization.supporting_modules.research_datasets import PROCESSED

    loader = ResearchDatasetLoader(PROCESSED, mode=ValidationMode.DEVELOPMENT)
    rows = loader.load_lighterage_references()
    assert any(row["rate_unit"] == "INR/GRT" for row in rows)
    assert all(row["data_classification"] == "research_only" for row in rows)
    with pytest.raises(ValueError, match="operational"):
        ResearchDatasetLoader(PROCESSED, mode=ValidationMode.OPERATIONAL).load_lighterage_references()
