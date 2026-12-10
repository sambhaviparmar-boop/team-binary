"""Reproduce the original screen and examine a fixed ensemble of frozen V2 paths."""

import argparse
from collections import Counter
from datetime import date
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from .generate_extension import CSV_NAME, MANIFEST_NAME, atomic_publish, json_bytes, read_observations
from .provider import HERE, PROXIES, days_between, file_sha, object_sha, read_json
from .statistics import plain_json, profile, spread_pairs
from .synthetic_provider import SyntheticProvider
from .validate_extension import continuity, metric_items, validate_observations


SPEC = HERE / "specs" / "v2"
RELEASE = HERE.parent / "data" / "simulated_live" / "2026-12-05-v2"
OUTPUT = RELEASE.parent / "phase_2_2"
CONFIG = HERE / "phase_2_2_config.json"


def wilson(count, total):
    p = count / total
    z = 1.959963984540054
    normalizer = 1 + z**2 / total
    radius = z * math.sqrt(p * (1 - p) / total + z**2 / (4 * total**2))
    center = p + z**2 / (2 * total)
    return {"count": count, "total": total, "fraction": p,
            "wilson_95": [max(0, (center - radius) / normalizer), min(1, (center + radius) / normalizer)]}


def describe(sample, canonical):
    values = np.asarray(sample, dtype=float)
    return {"min": float(values.min()), "max": float(values.max()), "mean": float(values.mean()),
            "quantiles_025_25_50_75_975": np.quantile(values, [.025, .25, .50, .75, .975]).tolist(),
            "canonical": float(canonical),
            "canonical_midrank_fraction": float(np.mean(values < canonical) + .5 * np.mean(values == canonical))}


class OriginalScreen:
    """Apply the archived Phase 2 bands to any same-calendar observation window."""

    def __init__(self, provider, archived):
        self.provider = provider
        self.names = [s["scenario_id"] for s in provider.scenarios]
        self.spreads = spread_pairs(provider.scenarios)
        self.assumptions = provider.config["acceptance"]
        self.catalog = archived["comparisons"]
        self.lookup = {(entry["family"], entry["series"], entry["metric"]): i
                       for i, entry in enumerate(self.catalog)}
        self.lower = np.asarray([entry["lower"] for entry in self.catalog])
        self.upper = np.asarray([entry["upper"] for entry in self.catalog])
        self.span = np.asarray([entry["observed_max"] - entry["observed_min"] for entry in self.catalog])
        # Rebuild the five historical metric vectors rather than assuming the archived bands are correct.
        observed = []
        for year in range(2021, 2026):
            window = provider.history.levels.loc[f"{year}-01-01":f"{year}-12-05"]
            values = profile(window, provider.history.flags.reindex(window.index), provider.extremes, self.spreads)
            observed.append(self.metric_vector(values)[0])
        minimum, maximum = np.min(observed, axis=0), np.max(observed, axis=0)
        pad = (maximum - minimum) * self.assumptions["historical_range_padding_fraction"]
        np.testing.assert_allclose(minimum - pad, self.lower, rtol=0, atol=1e-12)
        np.testing.assert_allclose(maximum + pad, self.upper, rtol=0, atol=1e-12)
        np.testing.assert_allclose(maximum - minimum, self.span, rtol=0, atol=1e-12)

    def metric_vector(self, stats):
        values = np.full(len(self.catalog), np.nan)
        primary = np.zeros(len(self.catalog), dtype=bool)
        for (family, series, metric, required), value in metric_items(stats, self.names):
            i = self.lookup[(family, series, metric)]
            values[i], primary[i] = value, required
        if not np.isfinite(values).all():
            raise ValueError("An original-screen metric was missing or nonfinite.")
        return values, primary

    def evaluate(self, frame, flags):
        stats = profile(frame, flags, self.provider.extremes, self.spreads)
        values, primary = self.metric_vector(stats)
        outside = np.flatnonzero((values < self.lower) | (values > self.upper))
        distance = np.maximum(self.lower - values, values - self.upper)
        severe = np.flatnonzero(primary & (self.span > 0)
                               & (distance > self.span * self.assumptions["material_single_series_extra_range"]))
        checks = Counter(entry["family"] for entry in self.catalog)
        counts = Counter(self.catalog[i]["family"] for i in outside)
        family_material = [key for key in checks
                           if counts[key] / checks[key] > self.assumptions["material_family_outside_fraction"]]
        seam = [name for name, result in continuity(frame, self.provider.history.levels).items() if result["material"]]
        return {"values": values.tolist(), "outside_indices": outside.tolist(), "severe_indices": severe.tolist(),
                "outside_by_family": {key: counts[key] for key in checks}, "material_families": family_material,
                "seam_breaches": seam, "material": bool(len(severe) or family_material or seam)}


def autocorrelations(frame, lag):
    # Center the two truncated vectors independently, matching Pandas autocorr.
    left, right = frame[:-lag].copy(), frame[lag:].copy()
    left -= left.mean(axis=0)
    right -= right.mean(axis=0)
    return (left * right).sum(axis=0) / np.sqrt((left**2).sum(axis=0) * (right**2).sum(axis=0))


def multiscale(frame, design):
    raw = frame.to_numpy()
    logs = np.log(raw)
    clock = np.arange(len(frame), dtype=float)
    clock -= clock.mean()
    detrended = logs - logs.mean(axis=0) - np.outer(clock, clock @ logs / (clock @ clock))
    thermal = [i for i, name in enumerate(frame) if name.endswith("/thermal_coal") and "/Capesize/" not in name]
    legacy = [i for i, name in enumerate(frame) if "/" in name and "/Capesize/" not in name]
    joint_log = logs[:, thermal].mean(axis=1)
    joint_detrended = detrended[:, thermal].mean(axis=1)
    daily, weekly = np.diff(logs, axis=0), logs[7:] - logs[:-7]
    result = {"common_log_sd": float(joint_log.std(ddof=1)),
              "common_detrended_log_sd": float(joint_detrended.std(ddof=1))}
    for scale, data in (("raw", raw), ("log", logs), ("detrended", detrended), ("daily", daily), ("weekly", weekly)):
        for lag in design["acf_lags"]:
            acf = autocorrelations(data, lag)
            result[f"acf_{scale}_{lag}_median"] = float(np.median(acf))
            result.update({f"acf_{scale}_{lag}/{name}": float(value) for name, value in zip(frame, acf)})
    for lag in design["acf_lags"]:
        result[f"common_acf_{lag}"] = float(autocorrelations(joint_log, lag))
        result[f"common_detrended_acf_{lag}"] = float(autocorrelations(joint_detrended, lag))
    for h in design["variance_ratio_horizons"]:
        changes = logs[h:] - logs[:-h]
        vr = changes.var(axis=0, ddof=1) / (h * daily.var(axis=0, ddof=1))
        result[f"variance_ratio_{h}_median"] = float(np.median(vr))
        result.update({f"variance_ratio_{h}/{name}": float(value) for name, value in zip(frame, vr)})
        result[f"common_variance_ratio_{h}"] = float(np.var(joint_log[h:] - joint_log[:-h], ddof=1)
                                                      / (h * np.var(np.diff(joint_log), ddof=1)))
    for h in (1, 7, 30):
        corr = np.corrcoef(logs[h:, legacy] - logs[:-h, legacy], rowvar=False)
        result[f"legacy_pairwise_return_corr_{h}"] = float(np.median(corr[np.triu_indices(len(legacy), k=1)]))
    return result


def windows(historical, days):
    matched = {str(year): historical.loc[f"{year}-01-01":f"{year}-12-05"] for year in range(2021, 2026)}
    rolling = {}
    for start in historical.index[historical.index.is_month_start]:
        i = historical.index.get_loc(start)
        chosen = historical.iloc[i:i + days]
        if len(chosen) == days:
            rolling[start.date().isoformat()] = chosen
    return matched, rolling


def simulate(seed, frozen, index):
    config = {**frozen.config, "master_seed": seed}
    boundary = {**frozen.boundary, "config_sha256": object_sha(config)}
    provider = SyntheticProvider(config, boundary, frozen.history)
    output, flags = [], []
    for day in days_between(index[0].date(), index[-1].date()):
        batch = provider.next_day(day)
        output.append([float(x) for x in provider.levels])
        flags.append([row["extreme_flag"] == "t" for row in batch.observations])
    levels = pd.DataFrame(output, index=index, columns=frozen.history.levels.columns)
    flags = pd.DataFrame(flags, index=index, columns=levels.columns[len(PROXIES):])
    return levels, flags


def run(design, output):
    seeds = design["diagnostic_seeds"]
    if len(seeds) != design["simulation_count"] or len(set(seeds)) != len(seeds):
        raise ValueError("The frozen ensemble requires the complete distinct seed list.")
    frozen = SyntheticProvider.from_repository(SPEC / "simulation_config.json", SPEC / "boundary_manifest.json")
    start, end = map(date.fromisoformat, (design["comparison_start"], design["comparison_cutoff"]))
    if frozen.config["master_seed"] != design["canonical_master_seed"] or frozen.config["master_seed"] in seeds:
        raise ValueError("The canonical seed must remain separate from the ensemble.")
    if start != frozen.first_date or end.isoformat() != read_json(RELEASE / MANIFEST_NAME)["last_observation_date"]:
        raise ValueError("Diagnostic dates must match the frozen release.")
    archived = read_json(RELEASE / "statistical_comparison.json")
    if file_sha(RELEASE / CSV_NAME) != read_json(RELEASE / MANIFEST_NAME)["csv_sha256"]:
        raise ValueError("Frozen V2 CSV hash changed.")
    canonical, flags = validate_observations(read_observations(RELEASE / CSV_NAME), frozen, end)
    screen = OriginalScreen(frozen, archived)
    canonical_screen = screen.evaluate(canonical, flags)
    np.testing.assert_allclose(canonical_screen["values"], [x["actual"] for x in screen.catalog], rtol=0, atol=1e-12)
    if canonical_screen["outside_indices"] != [i for i, x in enumerate(screen.catalog) if x["outside"]]:
        raise ValueError("Original screen does not reproduce the archived canonical breaches.")
    if canonical_screen["severe_indices"] != [i for i, x in enumerate(screen.catalog) if x["severe"]]:
        raise ValueError("Original screen does not reproduce the archived canonical severities.")
    simulation, simulated_flags = simulate(frozen.config["master_seed"], frozen, canonical.index)
    np.testing.assert_array_equal(simulation, canonical)
    np.testing.assert_array_equal(simulated_flags, flags.drop(columns="synthetic_market_shock"))

    canonical_metrics = multiscale(canonical, design)
    matched, rolling = windows(frozen.history.levels, len(canonical))
    reference = {category: {key: multiscale(window, design) for key, window in panel.items()}
                 for category, panel in (("matched", matched), ("rolling_month_start", rolling))}
    print(f"Reproduced canonical path and {len(screen.catalog)} archived metrics. "
          f"{len(matched)} matched and {len(rolling)} overlapping rolling windows.", flush=True)

    runs = []
    for i, seed in enumerate(seeds, 1):
        levels, simulated_flags = simulate(seed, frozen, canonical.index)
        result = screen.evaluate(levels, simulated_flags)
        runs.append({"seed": seed, "original": result, "multiscale": multiscale(levels, design)})
        if i % 32 == 0:
            print(f"Completed {i}/{len(seeds)} predetermined diagnostic paths.", flush=True)

    rates = {
        "any_original_material": wilson(sum(r["original"]["material"] for r in runs), len(runs)),
        "any_original_severe": wilson(sum(bool(r["original"]["severe_indices"]) for r in runs), len(runs)),
        "any_original_seam": wilson(sum(bool(r["original"]["seam_breaches"]) for r in runs), len(runs)),
        "by_family": {key: wilson(sum(key in r["original"]["material_families"] for r in runs), len(runs))
                      for key in canonical_screen["outside_by_family"]},
        "by_series_level_persistence": {
            entry["series"]: wilson(sum(i in r["original"]["outside_indices"] for r in runs), len(runs))
            for i, entry in enumerate(screen.catalog) if entry["family"] == "level persistence"},
    }
    pilot = {}
    for key in design["proposed_common_metrics"]:
        pilot[key] = {}
        for category, panel in reference.items():
            support = [m[key] for m in panel.values()]
            above = wilson(sum(r["multiscale"][key] > max(support) for r in runs), len(runs))
            pilot[key][category] = {
                "support": [min(support), max(support)], "canonical_above": canonical_metrics[key] > max(support),
                "ensemble_above": above, "central_signal": above["fraction"] >= design["proposed_component_triage_fraction"],
            }
    summary = {
        "config_file_sha256": file_sha(CONFIG), "canonical_release": canonical_screen,
        "original_catalog": screen.catalog, "breach_rates": rates,
        "persistence_breach_count_distribution": dict(sorted(Counter(
            str(r["original"]["outside_by_family"]["level persistence"]) for r in runs).items())),
        "persistence_count_at_least_canonical": wilson(sum(
            r["original"]["outside_by_family"]["level persistence"]
            >= canonical_screen["outside_by_family"]["level persistence"] for r in runs), len(runs)),
        "ensemble_original_distributions": [describe([r["original"]["values"][i] for r in runs], value)
                                            for i, value in enumerate(canonical_screen["values"])],
        "ensemble_multiscale_distributions": {key: describe([r["multiscale"][key] for r in runs], value)
                                              for key, value in canonical_metrics.items()},
        "historical_windows": reference, "proposed_pilot": pilot,
    }
    output.mkdir(parents=True, exist_ok=True)
    atomic_publish(output / "ensemble_summary.json", json_bytes(plain_json(summary)))
    rows = "\n".join(json.dumps(row, separators=(",", ":"), allow_nan=False) for row in runs) + "\n"
    atomic_publish(output / "ensemble_all_seeds.jsonl", rows.encode("utf-8"))
    return rates, pilot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    rates, _ = run(read_json(CONFIG), args.output_dir)
    print(f"Original material failures {rates['any_original_material']['count']}/{rates['any_original_material']['total']}.")


if __name__ == "__main__":
    main()
