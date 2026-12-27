"""Concurrency checks for full-history read coalescing, without a database."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from backend.app.database import freight_repository as repository


def test_pending_read_is_shared_but_completed_results_are_not_cached(monkeypatch):
    started, release = Event(), Event()
    calls = []

    def loader(**kwargs):
        calls.append(kwargs)
        started.set()
        assert release.wait(5)
        return object()

    monkeypatch.setattr(repository, "load_freight_observations", loader)
    with ThreadPoolExecutor(max_workers=3) as executor:
        first = executor.submit(repository.load_live_observations, "test-only")
        assert started.wait(5)
        # Observe followers obtaining the same pending Future before release.
        pending = repository._live_reads["test-only"]
        original_result = pending.result
        followers = []
        joined = Event()

        def result(*args, **kwargs):
            followers.append(True)
            if len(followers) == 2:
                joined.set()
            return original_result(*args, **kwargs)

        monkeypatch.setattr(pending, "result", result)
        second = executor.submit(repository.load_live_observations, "test-only")
        third = executor.submit(repository.load_live_observations, "test-only")
        assert joined.wait(5)
        release.set()
        assert first.result() is second.result() is third.result()
    assert len(calls) == 1
    assert calls[0]["require_capesize"] is True
    repository.load_live_observations("test-only")
    assert len(calls) == 2
    assert not repository._live_reads


def test_failed_read_is_not_retained_or_substituted(monkeypatch):
    calls = []

    def unavailable(**kwargs):
        calls.append(True)
        raise RuntimeError("test connection failure")

    monkeypatch.setattr(repository, "load_freight_observations", unavailable)
    for _ in range(2):
        with pytest.raises(RuntimeError, match="test connection failure"):
            repository.load_live_observations("test-only")
    assert len(calls) == 2
    assert not repository._live_reads
