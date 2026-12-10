"""Compare archived releases with matched historical persistence windows."""

import argparse
from datetime import date
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .generate_extension import CSV_NAME, MANIFEST_NAME, atomic_publish, json_bytes, read_observations
from .joint_freight import decode_legacy, encode_legacy, joint_residuals
from .persistence_trial import DESTINATION
from .provider import HERE, PROXIES, file_sha, read_json
from .statistics import annual_terms, plain_json
from .synthetic_provider import SyntheticProvider
from .validate_extension import validate_observations


END = date(2026, 12, 5)
LAGS = (1, 7, 14, 30)


def paired_block_interval(levels, block_days, reps=1000):
    """Resample contiguous lagged pairs, retaining original pairs at joins."""
    left, right = levels.to_numpy()[:-1], levels.to_numpy()[1:]
    n = len(left)
    if not 1 <= block_days <= n or reps < 1:
        raise ValueError("Block size and replicates must fit the adjacent-pair sample.")
    moments = np.column_stack((left, right, left * left, right * right, left * right))
    sums = np.vstack((np.zeros(moments.shape[1]), np.cumsum(moments, axis=0)))
    lengths = np.minimum(block_days, n - np.arange(0, n, block_days))
    rng = np.random.default_rng(2100 + block_days)
    starts = rng.integers(0, n - lengths + 1, size=(reps, len(lengths)))
    totals = (sums[starts + lengths] - sums[starts]).sum(axis=1) / n
    x, y, xx, yy, xy = np.split(totals, 5, axis=1)
    correlations = (xy - x * y) / np.sqrt((xx - x * x) * (yy - y * y))
    quantiles = np.quantile(correlations, (.025, .975), axis=0).T
    return dict(zip(levels.columns, quantiles.tolist()))


def corresponding_correlation(frame, lag):
    return frame.corrwith(frame.shift(lag))


def peer_correlation(returns):
    matrix = returns.corr().to_numpy()
    return float(np.median(matrix[np.triu_indices(len(matrix), 1)]))


def legacy_model_diagnostics(log, seasonal, reference, indices, equilibrium):
    joint = reference.joint
    legacy = log.to_numpy()[:, indices]
    crossings = {log.columns[indices[coking]]: int((legacy[:, coking] <= legacy[:, thermal]).sum())
                 for coking, thermal in joint["premiums"]}
    result = {"nonpositive_legacy_premium_dates": crossings}
    if any(crossings.values()):
        return result
    state = encode_legacy(legacy, joint["premiums"])
    eigenvalues, directions = np.linalg.eig(reference.joint_ar)
    i = int(np.argmax(abs(eigenvalues)))
    projector = np.outer(directions[:, i], np.linalg.inv(directions)[i]).real
    without_slow = state - (state - equilibrium) @ projector.T
    without_slow_levels = pd.DataFrame(np.exp([decode_legacy(row, joint["premiums"]) for row in without_slow]),
                                       columns=log.columns[indices])
    innov = joint_residuals(log.to_numpy(), seasonal, joint)
    proxy_effects = log.iloc[:, :2].diff().dropna().to_numpy() @ reference.joint_exposures.T
    result.update({
        "lag1_without_v2_slowest_legacy_component": corresponding_correlation(without_slow_levels, 1).to_dict(),
        "legacy_transformed_state_innovation_variance_under_v2": dict(zip(log.columns[indices], innov.var(axis=0, ddof=1))),
        "legacy_transformed_state_proxy_effect_variance_under_v2": dict(zip(log.columns[indices], proxy_effects.var(axis=0, ddof=1))),
    })
    return result


def window_diagnostics(frame, reference):
    log = np.log(frame)
    clock = np.arange(len(log), dtype=float)
    design = np.column_stack((np.ones(len(clock)), clock - clock.mean()))
    detrended = log - design @ np.linalg.lstsq(design, log, rcond=None)[0]
    seasonal = annual_terms(frame.index)
    equilibrium = np.column_stack((seasonal @ reference.proxy_eq.T, seasonal @ reference.rate_eq.T))
    joint = reference.joint
    legacy = list(joint["indices"])
    indices = np.asarray(legacy) + 2
    eq = seasonal @ reference.joint_equilibrium.T
    equilibrium[:, indices] = np.vstack([decode_legacy(row, joint["premiums"]) for row in eq])

    thermal = [i for i, name in enumerate(frame.columns) if i in indices and name.endswith("/thermal_coal")]
    common = log.iloc[:, thermal].mean(axis=1)

    transformed = {"level": frame, "log_level": log, "detrended_log": detrended,
                   "season_adjusted_log": log - equilibrium, "daily_log_return": log.diff(), "weekly_log_return": log.diff(7)}
    acf = {name: {str(lag): corresponding_correlation(values, lag).to_dict() for lag in LAGS}
           for name, values in transformed.items()}
    daily = transformed["daily_log_return"]
    result = {
        "dates": len(frame), "acf": acf, "log_level_sd": log.std().to_dict(),
        "daily_return_sd": daily.std().to_dict(), "weekly_return_sd": log.diff(7).std().to_dict(),
        "mean_rolling_30d_return_sd": daily.rolling(30).std().mean().to_dict(),
        "lag1_after_30_days": corresponding_correlation(frame.iloc[30:], 1).to_dict(),
        "lag1_after_60_days": corresponding_correlation(frame.iloc[60:], 1).to_dict(),
        **legacy_model_diagnostics(log, seasonal, reference, indices, eq),
        "legacy_common_log_level_sd": common.std(),
        "legacy_common_log_level_acf": {str(lag): common.autocorr(lag) for lag in LAGS},
        "legacy_median_pairwise_return_correlation": {str(lag): peer_correlation(log.iloc[:, indices].diff(lag))
                                                      for lag in (1, 7, 30)},
        "proxy_pair_daily_return_correlation": daily[PROXIES[0]].corr(daily[PROXIES[1]]),
        "daily_return_proxy_correlation": daily.corr().loc[:, list(PROXIES)].to_dict(),
        "adjacent_pair_moving_block_95pct": {str(days): paired_block_interval(frame, days) for days in (28, 56)},
    }
    return result


def load_release(folder, config, boundary):
    provider = SyntheticProvider.from_repository(config, boundary)
    csv_path = folder / CSV_NAME
    manifest = read_json(folder / MANIFEST_NAME)
    if manifest["last_observation_date"] != END.isoformat() or file_sha(csv_path) != manifest["csv_sha256"]:
        raise ValueError(f"Frozen cutoff or dataset checksum differs in {folder}.")
    actual, _ = validate_observations(read_observations(csv_path), provider, END)
    comparison = read_json(folder / "statistical_comparison.json")
    return actual, comparison


def comparison_table(windows, releases):
    rows = []
    for name in windows["v2"]["acf"]["level"]["1"]:
        history = [windows[str(year)]["acf"]["level"]["1"][name] for year in range(2021, 2026)]
        row = {"series": name, "historical_values": dict(zip(map(str, range(2021, 2026)), history)),
               "historical_median": float(np.median(history))}
        for version, comp in releases.items():
            entry = next(item for item in comp["comparisons"] if item["family"] == "level persistence" and item["series"] == name)
            actual = windows[version]["acf"]["level"]["1"][name]
            if abs(entry["actual"] - actual) > 1e-12:
                raise ValueError(f"Recomputed raw level ACF differs for {version} {name}.")
            band = [entry["lower"], entry["upper"]]
            if row.setdefault("band", band) != band:
                raise ValueError(f"Archived persistence bands differ for {version} {name}.")
            row[version] = {"acf": actual, "absolute_deviation": abs(actual - row["historical_median"]),
                            "status": "outside" if entry["outside"] else "within",
                            "severity": "severe" if entry["severe"] else "band breach" if entry["outside"] else "none"}
        rows.append(row)
    return rows


def run(include_v3):
    root = HERE.parent / "data" / "simulated_live"
    specs = {"v1": (root / "2026-12-05", HERE), "v2": (root / "2026-12-05-v2", HERE / "specs" / "v2")}
    if include_v3:
        specs["v3"] = root / "2026-12-05-v3", HERE / "specs" / "v3"
    reference = SyntheticProvider.from_repository(HERE / "specs/v2/simulation_config.json", HERE / "specs/v2/boundary_manifest.json")
    historical = reference.history.levels
    windows = {str(year): window_diagnostics(historical.loc[f"{year}-01-01":f"{year}-12-05"], reference)
               for year in range(2021, 2026)}
    releases = {}
    for version, (folder, spec) in specs.items():
        frame, comp = load_release(folder, spec / "simulation_config.json", spec / "boundary_manifest.json")
        windows[version] = window_diagnostics(frame, reference)
        releases[version] = comp
    matrix = reference.joint_ar
    eigenvalue = float(max(abs(np.linalg.eigvals(matrix))))
    audits = {v: {key: comp[key] for key in ("status", "families", "material_deviations", "shared_market_shock_days")}
              for v, comp in releases.items()}
    return plain_json({"matching_cutoff": END.isoformat(), "windows": windows,
                       "persistence_comparison": comparison_table(windows, releases), "release_validation": audits,
                       "v2_spectral_radius": eigenvalue, "v2_slowest_mode_half_life_days": np.log(.5)/np.log(eigenvalue),
                       "v2_proxy_spectral_radius": float(max(abs(np.linalg.eigvals(reference.proxy_ar))))})


def plot_persistence(rows, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    fig, ax = plt.subplots(figsize=(10, 7.6), layout="constrained")
    band_color, median_color, pass_color, fail_color = "#b4c0cf", "#485669", "#135c81", "#a42616"
    labels = []
    for i, row in enumerate(rows):
        name = row["series"]
        if "/" in name:
            route, vessel, commodity = name.split("/")
            name = f"{route[-3:]} / {vessel} / {commodity.split('_')[0]}"
        else:
            name = name.split("_")[0].upper() + " proxy"
        labels.append(name)
        ax.plot(row["band"], [i, i], color=band_color, lw=6, solid_capstyle="round")
        ax.plot(row["historical_median"], i, marker="|", markersize=12, markeredgewidth=1.6, color=median_color)
        ax.scatter(row["v1"]["acf"], i - .15, edgecolors="#657386", facecolors="white", s=34, zorder=3)
        v2 = row["v2"]
        ax.scatter(v2["acf"], i + .15, color=fail_color if v2["status"] == "outside" else pass_color, s=38, zorder=4)
    ax.set_yticks(range(len(labels)), labels)
    ax.invert_yaxis()
    ax.set_title("Lag-1 level persistence by series", loc="left", fontsize=16, fontweight="bold")
    ax.set_xlabel("Pearson autocorrelation of adjacent raw levels")
    ax.axvline(1, lw=1, color="#777777", linestyle="--")
    ax.grid(axis="x", alpha=.15)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.legend(handles=[
        Line2D([0], [0], color=band_color, lw=6, label="Historical band"),
        Line2D([0], [0], color=median_color, linestyle="none", marker="|", markersize=12, label="Historical median"),
        Line2D([0], [0], color="#657386", linestyle="none", marker="o", markerfacecolor="white", label="V1"),
        Line2D([0], [0], color=pass_color, linestyle="none", marker="o", label="V2 within band"),
        Line2D([0], [0], color=fail_color, linestyle="none", marker="o", label="V2 outside band"),
    ], frameon=False, ncol=5, loc="outside lower center", fontsize=9)
    fig.savefig(path, dpi=155)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-v3", action="store_true")
    parser.add_argument("--output", type=Path, default=DESTINATION / "persistence_diagnostics.json")
    parser.add_argument("--plot", action="store_true", help="Write the v1/v2 persistence comparison chart beside the JSON.")
    args = parser.parse_args()
    result = run(args.include_v3)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_publish(args.output, json_bytes(result))
    if args.plot:
        plot_persistence(result["persistence_comparison"], args.output.with_name("persistence_bands.png"))
    print(json.dumps(result["release_validation"], indent=2))


if __name__ == "__main__":
    main()
