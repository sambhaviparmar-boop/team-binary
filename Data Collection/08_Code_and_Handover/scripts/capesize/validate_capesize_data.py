"""Verify the Capesize research CSV and summarize its statistical behavior."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from . import generate_capesize_data as generator
else:
    import generate_capesize_data as generator

CONFIG_PATH, DATE, HERE, KEY, MANIFEST, PROXIES, RATE, UNRESOLVED = (
    generator.CONFIG_PATH, generator.DATE, generator.HERE, generator.KEY,
    generator.MANIFEST, generator.PROXIES, generator.RATE, generator.UNRESOLVED,
)
extreme_flags = generator.extreme_flags
load_canonical = generator.load_canonical
load_config = generator.load_config
sha256 = generator.sha256
shared_proxies = generator.shared_proxies


def validate(directory=HERE):
    config = load_config()
    original = load_canonical(config)
    path = directory / (config["dataset_name"] + ".csv")
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    cape = pd.read_csv(path, dtype={name: str for name in PROXIES}, keep_default_na=False)
    dates = pd.Index(pd.date_range(config["start_date"], config["end_date"]).strftime("%Y-%m-%d"), name=DATE)
    expected = {(s["route_id"], config["vessel_class"], s["commodity"]): s for s in config["scenarios"]}
    if (manifest["csv_sha256"] != sha256(path) or manifest["assumptions"] != config
            or manifest["config_sha256"] != sha256(CONFIG_PATH) or manifest["rows"] != len(cape)
            or manifest["columns"] != original.columns.tolist()
            or manifest["scenario_count"] != len(expected)
            or manifest["unresolved_database_columns"] != UNRESOLVED
            or manifest["artifact_status"] != "research_csv_requires_database_resolution"):
        raise ValueError("Manifest does not match the approved research artifact.")
    if cape.columns.tolist() != original.columns.tolist() or len(cape.columns) != 21:
        raise ValueError("Unexpected CSV schema.")
    if len(cape) != len(expected) * len(dates):
        raise ValueError("Unexpected Capesize observation count.")
    if cape["record_id"].duplicated().any() or set(cape["record_id"]) & set(original["record_id"]):
        raise ValueError("Record IDs must be unique across sources.")
    if cape.duplicated([DATE, *KEY]).any():
        raise ValueError("Duplicate scenario date.")
    if cape.drop(columns=UNRESOLVED).isna().any().any() or cape.drop(columns=UNRESOLVED).eq("").any().any():
        raise ValueError("Unexpected missing fields.")
    if not cape[UNRESOLVED].eq("").all().all():
        raise ValueError("Research CSV contains database-assigned metadata.")
    for field in ("rate_unit", "target_data_type", "index_data_type", "origin_port", "source_reference"):
        if not cape[field].eq(config[field]).all():
            raise ValueError(f"Unexpected value for {field}.")
    if not np.isfinite(cape[RATE]).all() or not cape[RATE].gt(0).all():
        raise ValueError("Rates must be finite and positive.")
    proxies = shared_proxies(original, dates)
    if not cape[PROXIES].reset_index(drop=True).equals(proxies.loc[cape[DATE]].reset_index(drop=True)):
        raise ValueError("Market proxies differ from the canonical series.")
    for key, group in cape.groupby(KEY):
        scenario = expected.get(key)
        group = group.sort_values(DATE)
        if scenario is None or not pd.Index(group[DATE]).equals(dates):
            raise ValueError(f"Unexpected scenario or incomplete daily series: {key}.")
        for field in ("destination_port", "route_distance_nm"):
            if not group[field].eq(scenario[field]).all():
                raise ValueError(f"Unexpected scenario {field}: {key}.")
        ids = "FIQ-CAPE-" + scenario["trade_lane_route_id"] + "-" + group[DATE].str.replace("-", "")
        if not ids.equals(group["record_id"]):
            raise ValueError(f"Unstable identifiers: {key}.")
        expected_flags = np.where(extreme_flags(group[RATE]), "t", "f")
        if not np.array_equal(expected_flags, group["extreme_flag"]):
            raise ValueError(f"Incorrect extreme flags: {key}.")
        for payload in group["raw_payload"].map(json.loads):
            if (payload.get("trade_lane_route_id") != scenario["trade_lane_route_id"]
                    or payload.get("generation_method") != config["generation_method"]
                    or payload.get("cargo_quantity_tonnes") != config["scenario_cargo_quantity_tonnes"]
                    or RATE in payload):
                raise ValueError(f"Invalid source provenance: {key}.")
    return original, cape


def report(directory, original, cape):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    frame = pd.concat([original.loc[original["vessel_class"].eq("Panamax")], cape])
    frame[DATE] = pd.to_datetime(frame[DATE])
    frame[PROXIES] = frame[PROXIES].astype(float)
    stats = []
    panels = []
    for key, group in frame.groupby(KEY):
        group = group.sort_values(DATE).set_index(DATE)
        rates = group[RATE]
        logs = np.log(group[[RATE, *PROXIES]])
        returns = logs.diff().dropna()
        coeffs = np.linalg.lstsq(
            np.column_stack([np.ones(len(returns)), returns[PROXIES]]), returns[RATE], rcond=None
        )[0]
        months = logs[RATE].groupby(logs.index.month).mean()
        stats.append({
            **dict(zip(KEY, key)), "min": rates.min(), "max": rates.max(), "mean": rates.mean(),
            "std": rates.std(), "daily_log_return_volatility": returns[RATE].std(),
            "lag_1_log_rate_autocorrelation": logs[RATE].autocorr(),
            "bdi_level_corr": logs[RATE].corr(logs[PROXIES[0]]),
            "bpi_level_corr": logs[RATE].corr(logs[PROXIES[1]]),
            "bdi_return_corr": returns[RATE].corr(returns[PROXIES[0]]),
            "bpi_return_corr": returns[RATE].corr(returns[PROXIES[1]]),
            "bdi_return_beta": coeffs[1], "bpi_return_beta": coeffs[2],
            "extreme_frequency": group["extreme_flag"].eq("t").mean(),
            "seasonal_amplitude_proxy": (months.max() - months.min()) / 2,
            "max_absolute_log_return": returns[RATE].abs().max(),
            "q05": rates.quantile(.05), "q50": rates.median(), "q95": rates.quantile(.95),
        })
        panels.append(rates.rename(key))
    stats = pd.DataFrame(stats)
    panel = pd.concat(panels, axis=1)
    comparison = panel.stack([0, 2], future_stack=True)
    ratios = (comparison["Capesize"] / comparison["Panamax"]).rename("ratio").reset_index()
    summary = ratios.groupby(["level_1", "level_2"])["ratio"].agg(
        min="min", mean="mean", median="median", max="max", above_panamax=lambda values: values.gt(1).mean()
    )
    stats.to_csv(directory / "validation_statistics.csv", index=False)
    summary.rename_axis(["route_id", "commodity"]).to_csv(directory / "validation_rate_ratios.csv")
    panel.corr().to_csv(directory / "validation_level_correlations.csv")
    np.log(panel).diff().corr().to_csv(directory / "validation_return_correlations.csv")
    figure, axes = plt.subplots(2, 2, figsize=(12, 7), sharex=True, sharey=True, layout="constrained")
    for (route, commodity), ax in zip(sorted(set((key[0], key[2]) for key in panel)), axes.flat):
        for vessel, color in [("Panamax", "#54708a"), ("Capesize", "#be521b")]:
            ax.plot(panel[(route, vessel, commodity)], label=vessel, color=color, lw=1)
        ax.set_title(f"{route} | {commodity.replace('_', ' ')}")
        ax.set_ylabel("USD/DMT")
    axes[0, 0].legend()
    figure.savefig(directory / "validation_rate_history.png", dpi=140)
    plt.close(figure)
    figure, axes = plt.subplots(1, 2, figsize=(12, 4), layout="constrained")
    for (route, vessel, commodity), rates in panel.items():
        if vessel == "Capesize":
            label = f"{route[-3:]} {commodity.split('_')[0]}"
            monthly = np.log(rates).groupby(rates.index.month).mean()
            axes[0].plot(monthly.index, monthly - np.log(rates).mean(), marker=".", label=label)
    axes[0].set(xlabel="Calendar month", ylabel="Mean log rate minus overall mean", title="Capesize seasonality")
    axes[0].legend()
    for vessel, color in [("Panamax", "#54708a"), ("Capesize", "#be521b")]:
        rates = frame.loc[frame["vessel_class"].eq(vessel), RATE]
        axes[1].hist(rates, bins=36, density=True, alpha=.5, color=color, label=vessel)
    axes[1].set(xlabel="USD/DMT", ylabel="Density", title="Matched route and commodity rate distributions")
    axes[1].legend()
    figure.savefig(directory / "validation_distribution_seasonality.png", dpi=140)
    plt.close(figure)
    generated = stats[stats["vessel_class"].eq("Capesize")]
    report_text = (
        "# Synthetic Capesize validation\n\n"
        f"Structural checks passed for {len(cape):,} observations, "
        f"{cape.groupby(KEY).ngroups} daily series and {cape.shape[1]} columns. "
        f"The calibrated input retained all {len(original):,} records and matched its pinned SHA-256. "
        "Only the database-assigned source ID, lane ID and import timestamp are blank. "
        "Each date uses the original synthetic BDI and BPI proxies.\n\n"
        f"Capesize rates range from {generated['min'].min():.2f} to {generated['max'].max():.2f} USD/DMT. "
        f"Daily log-return volatility is {generated['daily_log_return_volatility'].min():.2%} to "
        f"{generated['daily_log_return_volatility'].max():.2%}. "
        f"The largest absolute daily log return is {generated['max_absolute_log_return'].max():.2%}. "
        f"Extremes account for {generated['extreme_frequency'].min():.2%} to "
        f"{generated['extreme_frequency'].max():.2%} of days. "
        f"The Capesize/Panamax rate ratio exceeds 1 on {ratios['ratio'].gt(1).mean():.1%} of matched dates.\n\n"
        "The plots and correlation tables show where the independent scenario innovations and "
        "common seasonal assumption diverge from Panamax. Daily market-return correlations and "
        "OLS sensitivities are descriptive diagnostics. The short-tailed Gaussian component, "
        "independent shocks and simulated proxies limit realism. No external fixture series is "
        "available for assessing price behavior or commercial calibration.\n"
    )
    (directory / "validation_report.md").write_text(report_text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=HERE)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    original, cape = validate(args.directory)
    if args.report:
        report(args.directory, original, cape)
    print(f"Validated {len(cape):,} Capesize rows and {len(original):,} original rows.")


if __name__ == "__main__":
    main()
