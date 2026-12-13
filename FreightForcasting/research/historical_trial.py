"""Compare simulation assumptions with a 2025 synthetic holdout using 2021–2024 fits."""

from datetime import date
import json
from statistics import median

import numpy as np
import pandas as pd

from FreightForcasting.simulated_live.historical import History, build_boundary, load_history
from FreightForcasting.simulated_live.provider import CONFIG_PATH, HERE, RATE, days_between, object_sha, read_json
from FreightForcasting.simulated_live.statistics import spread_pairs
from FreightForcasting.simulated_live.synthetic_provider import SyntheticProvider


def legacy_correlation(levels, days):
    legacy = levels[[name for name in levels if "/Capesize/" not in name]]
    matrix = np.log(legacy).diff(days).corr().to_numpy()
    return float(np.median(matrix[np.triu_indices(len(matrix), k=1)]))


def main():
    original = read_json(CONFIG_PATH)
    joint = read_json(HERE / "specs" / "v2" / "simulation_config.json")
    full = load_history(original)
    levels = full.levels.loc[:"2024-12-31"]
    expected = full.levels.loc["2025-01-01":"2025-12-05"].iloc[:, 2:]
    scenarios = [{**s, "historical_rows": len(levels), "closing_rate_usd_dmt": levels.iloc[-1][s["scenario_id"]]}
                 for s in full.scenarios]
    training = History(levels, full.flags.reindex(levels.index), scenarios)
    pairs = [(left, right) for left, right, relation in spread_pairs(scenarios)
             if relation in ("commodity", "destination") and "Capesize" not in left and "Capesize" not in right]
    actual_spreads = np.asarray([(expected[left] - expected[right]).median() for left, right in pairs])
    actual_persistence = expected.apply(lambda series: series.autocorr()).to_numpy()
    actual_corr = {d: legacy_correlation(expected, d) for d in (1, 7, 30)}
    results = {"fit_end": "2024-12-31", "validation_days": len(expected), "trial_seeds": list(range(8)),
               "observed_legacy_return_correlations": actual_corr, "models": {}}
    for design in (original, joint):
        trials = []
        historical_config = {**design, "historical_end": "2024-12-31", "first_observation_date": "2025-01-01"}
        frozen_fit = build_boundary(historical_config, training)
        for seed in results["trial_seeds"]:
            config = {**historical_config, "master_seed": seed}
            provider = SyntheticProvider(config, {**frozen_fit, "config_sha256": object_sha(config)}, training)
            rows = []
            for day in days_between(date(2025, 1, 1), date(2025, 12, 5)):
                batch = provider.next_day(day)
                rows.append([float(row[RATE]) for row in batch.observations])
            simulated = pd.DataFrame(rows, index=expected.index, columns=expected.columns)
            spreads = np.asarray([(simulated[left] - simulated[right]).median() for left, right in pairs])
            persistence = simulated.apply(lambda series: series.autocorr()).to_numpy()
            trials.append({
                "median_spread_mae_usd_dmt": float(np.mean(abs(spreads - actual_spreads))),
                "persistence_mae": float(np.mean(abs(persistence - actual_persistence))),
                **{f"{d}d_legacy_correlation_absolute_error": abs(legacy_correlation(simulated, d) - actual_corr[d])
                   for d in actual_corr},
            })
        results["models"][design["version"]] = {metric: median(trial[metric] for trial in trials) for metric in trials[0]}
    print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
