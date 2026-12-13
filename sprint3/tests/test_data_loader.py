from datetime import datetime
from pathlib import Path

import pytest

from sprint3.optimization.reference_data.data_loader import TomlReferenceDataLoader
from sprint3.optimization.cargo_request.schemas import (
    DataStatus,
    MissingRequiredDataError,
    ValidationMode,
)


FIXTURES = Path(__file__).parent / "fixtures"


def test_development_loader_preserves_synthetic_tags_dates_and_tide_data():
    loader = TomlReferenceDataLoader(FIXTURES, mode=ValidationMode.DEVELOPMENT)
    snapshot = loader.load_snapshot(
        as_of=datetime(2026, 12, 5, 12),
        entity_ids=("synthetic-panamax", "synthetic-haldia"),
    )
    assert len(snapshot["vessels"]) == 1
    assert len(snapshot["ports"]) == 1
    vessel = snapshot["vessels"][0]
    assert vessel.provenance.data_status is DataStatus.ASSUMED
    assert vessel.source_tag == "synthetic"
    assert vessel.provenance.effective_from.isoformat() == "2026-01-01"
    assert len(snapshot["tide_windows"]) == 1


def test_operational_loader_rejects_synthetic_and_incomplete_repository_data():
    fixture_loader = TomlReferenceDataLoader(FIXTURES, mode=ValidationMode.OPERATIONAL)
    with pytest.raises(MissingRequiredDataError, match="verified provenance"):
        fixture_loader.load_snapshot(as_of=datetime(2026, 12, 5))

    repository_loader = TomlReferenceDataLoader(mode=ValidationMode.OPERATIONAL)
    with pytest.raises(MissingRequiredDataError) as error:
        repository_loader.load_snapshot(as_of=datetime(2026, 12, 5))
    assert any("vessel:" in field for field in error.value.missing_fields)


def test_loader_does_not_silently_accept_unknown_ids():
    loader = TomlReferenceDataLoader(FIXTURES)
    with pytest.raises(MissingRequiredDataError, match="entity:unknown"):
        loader.load_snapshot(
            as_of=datetime(2026, 12, 5), entity_ids=("unknown",)
        )
