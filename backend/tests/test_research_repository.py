"""Reader isolation checks using code-only temporary fixtures, no research data."""

import pytest

from backend.app.database import research_repository as repository


def test_child_inherits_only_runtime_settings_not_database_or_unrelated_secrets(monkeypatch):
    for name in ("DATABASE_URL", "PGPASSWORD", "FREIGHTIQ_RESEARCH_SYNC_URL", "UNRELATED_API_KEY", "PYTHONPATH"):
        monkeypatch.setenv(name, "test-only-secret")
    environment = repository.reader_environment()
    assert "test-only-secret" not in environment.values()
    assert environment["PYTHONDONTWRITEBYTECODE"] == "1"
    assert environment["PYTHONNOUSERSITE"] == "1"


def test_source_verification_allows_line_endings_but_rejects_changed_code(tmp_path, monkeypatch):
    current, existing = tmp_path / "current", tmp_path / "existing"
    for root in (current, existing):
        (root / "FreightForcasting").mkdir(parents=True)
    (current / "FreightForcasting/reader.py").write_bytes(b'"""Test code only."""\n')
    counterpart = existing / "FreightForcasting/reader.py"
    counterpart.write_bytes(b'\xef\xbb\xbf"""Test code only."""\r\n')
    monkeypatch.setattr(repository, "ROOT", current)
    repository.verify_reader_workspace(existing)
    counterpart.write_text('"""Different implementation."""\n')
    with pytest.raises(repository.ResearchUnavailable) as error:
        repository.verify_reader_workspace(existing)
    assert error.value.code == "RESEARCH_READER_VERSION_MISMATCH"


def test_unconfigured_reader_returns_unavailable_without_launching_a_process(monkeypatch):
    monkeypatch.setattr(repository, "research_root", lambda: None)
    monkeypatch.setattr(repository.subprocess, "run", lambda *args, **kwargs: pytest.fail("Unexpected child process"))
    with pytest.raises(repository.ResearchUnavailable) as error:
        repository.ResearchRepository().load({})
    assert error.value.code == "RESEARCH_NOT_CONFIGURED"
