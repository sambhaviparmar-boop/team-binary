"""Select common-mode refinements on expanding historical folds only."""

import argparse
from datetime import date
import json
from pathlib import Path
from statistics import median

import numpy as np
import pandas as pd

from .historical import History, build_boundary, load_history
from .provider import HERE, PROXIES, RATE, days_between, object_sha, read_json
from .statistics import spread_pairs
from .synthetic_provider import SyntheticProvider


DESTINATION = HERE.parent / "data" / "simulated_live" / "phase_2_1"
V2_CONFIG = HERE / "specs" / "v2" / "simulation_config.json"
METHODS = ("v2", "within_year_ar1", "within_year_variogram")
YEARS = (2023, 2024, 2025)
SEEDS = tuple(range(8))
GUARDRAILS = {
    "destination_spread": 0.25, "commodity_spread": 0.25, "vessel_class_spread": 0.25,
    "daily_quantiles": 0.05, "weekly_quantiles": 0.05, "rolling_volatility": 0.05,
    "monthly_levels": 0.02, "corr_1d": 0.03, "corr_7d": 0.03, "corr_30d": 0.03,
    "proxy_corr": 0.03, "extreme_frequency": 0.005,
}


def evaluate(frame, training, thresholds, max_move, pairs):
    log = np.log(frame)
    daily = log.diff().dropna()
    freight = frame.columns[2:]
    legacy = [name for name in freight if "/Capesize/" not in name]
    t = np.triu_indices(len(freight), k=1)
    proxy_corr = daily.corr().loc[freight, list(PROXIES)].to_numpy()
    values = {
        "persistence": frame[legacy].apply(pd.Series.autocorr).to_numpy(),
        "daily_quantiles": daily.quantile([.05, .5, .95]).to_numpy(),
        "weekly_quantiles": log.diff(7).dropna().quantile([.05, .5, .95]).to_numpy(),
        "rolling_volatility": np.log(daily.rolling(30).std().mean().to_numpy()),
        "monthly_levels": (log.groupby(log.index.month).mean() - log.mean()).to_numpy(),
        "proxy_corr": proxy_corr,
        "extreme_frequency": np.asarray([(daily[name] - thresholds[name]["median"]).abs()
                                        .gt(thresholds[name]["threshold"]).mean() for name in frame]),
    }
    for lag in (1, 7, 30):
        values[f"corr_{lag}d"] = log[freight].diff(lag).corr().to_numpy()[t]
    for relation in ("destination", "commodity", "vessel_class"):
        values[f"{relation}_spread"] = np.asarray([(frame[left] - frame[right]).median()
                                                   for left, right, kind in pairs if kind == relation])
    seam = int((np.log(frame.iloc[0] / training.iloc[-1]).abs() > max_move).sum())
    return values, seam


def run_trials():
    original = read_json(V2_CONFIG)
    full = load_history(original)
    pairs = spread_pairs(full.scenarios)
    trials = {method: [] for method in METHODS}
    failures = {method: [] for method in METHODS}
    fitted = {method: {} for method in METHODS}
    for year in YEARS:
        prior = f"{year - 1}-12-31"
        start, end = date(year, 1, 1), date(year, 12, 5)
        actual = full.levels.loc[start:end]
        training = full.levels.loc[:prior]
        maximum = np.log(training).diff().abs().max()
        scenarios = [{**s, "historical_rows": len(training), "closing_rate_usd_dmt": training.iloc[-1][s["scenario_id"]]}
                     for s in full.scenarios]
        holdout = History(training, full.flags.reindex(training.index), scenarios)
        scales = {f"{name}_quantiles": np.log(actual).diff(lag).std().to_numpy()
                  for name, lag in (("daily", 1), ("weekly", 7))}
        for method in METHODS:
            config = {**original, "historical_end": prior, "first_observation_date": start.isoformat()}
            if method != "v2":
                config["legacy_common_process"] = method
            try:
                fit = build_boundary(config, holdout)
                joint = fit["parameters"]["joint_legacy"]
                spectral_radius = max(abs(np.linalg.eigvals(joint["ar"])))
                fitted[method][str(year)] = {"spectral_radius": float(spectral_radius),
                                             "common_rho": joint.get("common_level", {}).get("rho")}
                reference, _ = evaluate(actual, training, fit["fixed_extreme_thresholds"], maximum, pairs)
                for seed in SEEDS:
                    trial_config = {**config, "master_seed": seed}
                    provider = SyntheticProvider(trial_config, {**fit, "config_sha256": object_sha(trial_config)}, holdout)
                    rows = []
                    for day in days_between(start, end):
                        batch = provider.next_day(day)
                        rows.append([*(float(batch.observations[0][name]) for name in PROXIES),
                                     *(float(row[RATE]) for row in batch.observations)])
                    observed, seam = evaluate(pd.DataFrame(rows, columns=actual.columns, index=actual.index), training,
                                              fit["fixed_extreme_thresholds"], maximum, pairs)
                    errors = {k: float(np.mean(np.abs(value - reference[k]) / scales.get(k, 1)))
                              for k, value in observed.items()}
                    trials[method].append({"year": year, "seed": seed, "seam_breaches": seam, **errors})
            except ValueError as error:
                failures[method].append({"year": year, "error": str(error)})

    metrics = ("persistence", *GUARDRAILS)
    if len(trials["v2"]) != len(YEARS) * len(SEEDS):
        raise ValueError(f"Incomplete v2 historical reference trials: {failures['v2']}.")
    summaries = {}
    for method, records in trials.items():
        if not records:
            summaries[method] = {"eligible": False, "reasons": ["No completed trials."]}
            continue
        summaries[method] = {
            "median_errors": {metric: median(row[metric] for row in records) for metric in metrics},
            "persistence_by_year": {str(year): median(row["persistence"] for row in records if row["year"] == year)
                                    for year in YEARS if any(row["year"] == year for row in records)},
            "seam_breaches": sum(row["seam_breaches"] for row in records),
        }
    base = summaries["v2"]
    for method in METHODS[1:]:
        summary = summaries[method]
        if "median_errors" not in summary:
            continue
        reasons = []
        errors = summary["median_errors"]
        if failures[method] or len(trials[method]) != len(YEARS) * len(SEEDS):
            reasons.append("Incomplete or unstable historical fold.")
        improvements = sum(value < base["persistence_by_year"][year] for year, value in summary["persistence_by_year"].items())
        if errors["persistence"] >= base["median_errors"]["persistence"] or improvements < 2:
            reasons.append("Persistence did not improve overall and in at least two folds.")
        for metric, tolerance in GUARDRAILS.items():
            ref = base["median_errors"][metric]
            if errors[metric] - ref > max(ref * .25, tolerance):
                reasons.append(f"Historical guardrail exceeded: {metric}.")
        if summary["seam_breaches"] > base["seam_breaches"]:
            reasons.append("More historical seam breaches than v2.")
        summary.update(eligible=not reasons, reasons=reasons, improved_folds=improvements)
    eligible = [method for method in METHODS[1:] if summaries[method]["eligible"]]
    selected = min(eligible, key=lambda method: summaries[method]["median_errors"]["persistence"], default=None)
    return {"trial_seeds": SEEDS, "holdout_years": YEARS, "guardrail_tolerances": GUARDRAILS,
            "fit_parameters": fitted, "results": trials, "summaries": summaries, "failures": failures, "selected": selected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DESTINATION / "historical_trials.json")
    args = parser.parse_args()
    result = run_trials()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(json.dumps({"selected": result["selected"], "summaries": result["summaries"]}, indent=2))


if __name__ == "__main__":
    main()
