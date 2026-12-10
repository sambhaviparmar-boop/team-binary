from validation.sprint3.market_replay import replay_origins, run_replay


def test_replay_is_point_in_time_and_synthetic():
    origins = replay_origins()
    assert origins == tuple(sorted(origins))
    rows = run_replay()
    assert len(rows) == 3
    assert all(row["classification"].startswith(("synthetic", "blocked")) for row in rows)
