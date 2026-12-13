"""Joint bootstrap sensitivity for observed adjacent-pair ACF statistics."""

import argparse
from datetime import date
from pathlib import Path

import numpy as np

from .acceptance_review import CONFIG, OUTPUT, RELEASE, SPEC, windows
from .generate_extension import CSV_NAME, atomic_publish, json_bytes, read_observations
from .persistence_diagnostics import paired_block_interval
from .provider import read_json
from .synthetic_provider import SyntheticProvider
from .validate_extension import validate_observations


def stationary_pair_interval(frame, mean_block, reps, rng):
    data = frame.to_numpy(dtype=float)
    data = data - data.mean(axis=0)
    left, right = data[:-1], data[1:]
    n = len(left)
    if not 1 <= mean_block <= n or reps < 1:
        raise ValueError("The stationary bootstrap requires a valid pair-block length and replicate count.")
    # The circular index is into intact lagged pairs. It never creates a price jump.
    restarts = rng.random((reps, n)) < 1 / mean_block
    new_starts = rng.integers(n, size=(reps, n))
    indices = new_starts.copy()
    for step in range(1, n):
        indices[:, step] = np.where(restarts[:, step], new_starts[:, step], (indices[:, step - 1] + 1) % n)
    x, y = left[indices], right[indices]
    x -= x.mean(axis=1, keepdims=True)
    y -= y.mean(axis=1, keepdims=True)
    acf = (x * y).sum(axis=1) / np.sqrt((x**2).sum(axis=1) * (y**2).sum(axis=1))
    return dict(zip(frame.columns, np.quantile(acf, [.025, .975], axis=0).T.tolist()))


def leave_one_year_out(matched, metric):
    """Persistence-only sensitivity with four reference windows in each fold."""
    checks = {}
    for held_out in matched:
        reference = np.stack([metric[year] for year in matched if year != held_out])
        span = reference.max(axis=0) - reference.min(axis=0)
        lower, upper = reference.min(axis=0) - .5 * span, reference.max(axis=0) + .5 * span
        value = metric[held_out]
        distance = np.maximum(lower - value, value - upper)
        names = matched[held_out].columns
        checks[held_out] = {"outside": names[distance > 0].tolist(),
                            "severe": names[(span > 0) & (distance > span)].tolist()}
    return checks


def run(design):
    provider = SyntheticProvider.from_repository(SPEC / "simulation_config.json", SPEC / "boundary_manifest.json")
    canonical, _ = validate_observations(read_observations(RELEASE / CSV_NAME), provider,
                                          date.fromisoformat(design["comparison_cutoff"]))
    matched, _ = windows(provider.history.levels, len(canonical))
    actuals = {name: frame.corrwith(frame.shift(1)).to_numpy()
               for name, frame in matched.items()}
    diagnostics = {}
    for name, frame in {**matched, "canonical_v2": canonical}.items():
        intervals = {"moving": {}, "stationary": {}}
        for length in design["bootstrap_block_days"]:
            intervals["moving"][str(length)] = paired_block_interval(frame, length, reps=design["bootstrap_replicates"])
            rng = np.random.default_rng(design["stationary_bootstrap_seed"] + length)
            intervals["stationary"][str(length)] = stationary_pair_interval(
                frame, length, design["bootstrap_replicates"], rng)
        diagnostics[name] = {"dates": len(frame), "acf1": frame.corrwith(frame.shift(1)).to_dict(), "intervals": intervals}
    return {"windows": diagnostics, "level_persistence_only_leave_one_year_out": leave_one_year_out(matched, actuals)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    result = run(read_json(CONFIG))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    atomic_publish(args.output_dir / "bootstrap_sensitivity.json", json_bytes(result))
    print(f"Computed paired moving and stationary bootstrap intervals for {len(result['windows'])} windows.")


if __name__ == "__main__":
    main()
