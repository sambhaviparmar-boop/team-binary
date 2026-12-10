"""Validate synthetic freight CSVs and report historical consistency without model scoring."""

import argparse
from collections import Counter, defaultdict
from datetime import date
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from .generate_extension import (
    CHECKPOINT_NAME, CSV_NAME, MANIFEST_NAME, atomic_publish, json_bytes, keyed_rows,
    last_levels, read_commitments, read_observations,
)
from .provider import (
    BOUNDARY_PATH, CONFIG_PATH, CSV_COLUMNS, DEFAULT_OUTPUT, INDEX_TYPE, PROXIES, RATE, TARGET_TYPE,
    UNIT, UNRESOLVED, completed_day, days_between, file_sha, read_json, record_id,
)
from .statistics import plain_json, profile, spread_pairs
from .synthetic_provider import ASSUMPTIONS, SOURCE, SyntheticProvider, published


def validate_observations(rows, provider, through):
    keyed = keyed_rows(rows, provider, through)
    days = list(days_between(provider.first_date, through))
    keys = [tuple(s["key"]) for s in provider.scenarios]
    expected = [(day, key) for day in days for key in keys]
    if not days or list(keyed) != expected:
        raise ValueError("The extension must contain all 12 scenarios in canonical order on every date.")
    closes = {s["scenario_id"]: s["closing_rate_usd_dmt"] for s in provider.scenarios}
    records, flags = [], []
    for day in days:
        values, day_flags, proxy_pairs, shocks = {}, {}, set(), set()
        for key, scenario in zip(keys, provider.scenarios):
            row = keyed[day, key]
            name = scenario["scenario_id"]
            if set(row) != set(CSV_COLUMNS) or any(not row[k] for k in CSV_COLUMNS if k not in UNRESOLVED):
                raise ValueError(f"Required fields are missing for {name} on {day}.")
            if (row["record_id"] != record_id(provider.version, key, day)
                    or row["assessment_date"] != day.isoformat()
                    or row["rate_unit"] != UNIT or row["target_data_type"] != TARGET_TYPE
                    or row["index_data_type"] != INDEX_TYPE
                    or row["source_reference"] != SOURCE or row["assumptions_notes"] != ASSUMPTIONS
                    or any(row[field] for field in UNRESOLVED)
                    or any(row[field] != scenario[field] for field in ("origin_port", "destination_port", "route_distance_nm"))):
                raise ValueError(f"Incorrect schema or scenario metadata for {name} on {day}.")
            payload = json.loads(row["raw_payload"])
            lineage = {**provider.provenance, "scenario_identity": name, "observation_date": day.isoformat(),
                       "origin_country": scenario["origin_country"], "destination_country": scenario["destination_country"]}
            if (any(payload.get(field) != value for field, value in lineage.items())
                    or type(payload.get("synthetic_market_shock")) is not bool):
                raise ValueError(f"Incorrect synthetic lineage for {name} on {day}.")
            numeric = {field: float(row[field]) for field in (RATE, *PROXIES)}
            if any(published(value) != row[field] for field, value in numeric.items()):
                raise ValueError(f"Invalid published numeric precision for {name} on {day}.")
            rate = numeric[RATE]
            limit = provider.extremes[name]
            flag = abs(math.log(rate / closes[name]) - limit["median"]) > limit["threshold"]
            if row["extreme_flag"] != ("t" if flag else "f"):
                raise ValueError(f"Incorrect fixed-threshold extreme flag for {name} on {day}.")
            closes[name] = rate
            values[name] = rate
            day_flags[name] = flag
            proxy_pairs.add(tuple(numeric[field] for field in PROXIES))
            shocks.add(payload["synthetic_market_shock"])
        if len(proxy_pairs) != 1 or len(shocks) != 1:
            raise ValueError(f"Inconsistent shared market inputs on {day}.")
        records.append({**dict(zip(PROXIES, proxy_pairs.pop())), **values})
        flags.append({**day_flags, "synthetic_market_shock": shocks.pop()})
    index = pd.DatetimeIndex(days, name="assessment_date")
    return pd.DataFrame(records, index=index), pd.DataFrame(flags, index=index)


def matched_end(year, end):
    try:
        return end.replace(year=year)
    except ValueError:
        return date(year, 2, 28)


def metric_items(result, names):
    for name, stats in result["series"].items():
        for category, metric, family, primary in (
            ("level", "median", "median levels", True),
            ("daily_log_return", "sd", "daily volatility", True),
            ("weekly_log_return", "sd", "weekly volatility", True),
            ("rolling_30d_volatility", "mean", "rolling volatility", True),
            ("daily_log_return", "p01", "daily return tails", False),
            ("daily_log_return", "p99", "daily return tails", False),
            ("weekly_log_return", "p01", "weekly return tails", False),
            ("weekly_log_return", "p99", "weekly return tails", False),
        ):
            yield (family, name, metric, primary), stats[category][metric]
        for metric, family, primary in (
            ("level_autocorrelation_1d", "level persistence", True),
            ("return_autocorrelation_1d", "return persistence", False),
            ("absolute_return_autocorrelation_1d", "absolute return persistence", False),
            ("fixed_threshold_extreme_rate", "extreme frequency", False),
        ):
            yield (family, name, metric, primary), stats[metric]
        for month, value in stats["monthly_log_level_vs_window_mean"].items():
            yield ("monthly seasonality", name, month, False), value
        if name not in PROXIES:
            for proxy, value in stats["proxy_return_correlations"].items():
                yield ("freight-proxy dependence", name, proxy, False), value
    corr = result["daily_return_correlations"]
    for i, left in enumerate(names):
        for right in names[i + 1:]:
            yield ("cross-scenario dependence", f"{left} | {right}", "daily return correlation", False), corr[left][right]
    yield ("proxy dependence", "BDI | BPI", "daily return correlation", False), corr[PROXIES[0]][PROXIES[1]]
    for pair, stats in result["scenario_spreads"].items():
        for metric, value in (("median USD/DMT", stats["spread_usd_dmt"]["median"]),
                              ("left above right frequency", stats["left_above_right_fraction"])):
            yield (f"{stats['relationship']} spreads", pair, metric, False), value


def continuity(levels, history):
    closes = history.iloc[-1]
    historical_max = np.log(history).diff().abs().max()
    result = {}
    for name in levels:
        first_return = math.log(levels[name].iloc[0] / closes[name])
        result[name] = {
            "historical_close": closes[name], "january_1_level": levels[name].iloc[0],
            "first_day_log_return": first_return, "historical_max_absolute_daily_log_return": historical_max[name],
            "first_7_days_log_return": math.log(levels[name].iloc[6] / closes[name]) if len(levels) >= 7 else None,
            "first_30_days_log_return": math.log(levels[name].iloc[29] / closes[name]) if len(levels) >= 30 else None,
            "material": abs(first_return) > historical_max[name],
        }
    return result


def compare_statistics(levels, flags, provider, year):
    selected = levels.loc[str(year)]
    start, end = selected.index[0].date(), selected.index[-1].date()
    history = provider.history
    spreads = spread_pairs(provider.scenarios)
    threshold = provider.extremes
    assumptions = provider.config["acceptance"]
    names = [s["scenario_id"] for s in provider.scenarios]
    generated = profile(selected, flags.reindex(selected.index), threshold, spreads)
    baselines = {}
    for prior_year in sorted(history.levels.index.year.unique()):
        window = history.levels.loc[matched_end(prior_year, start):matched_end(prior_year, end)]
        baselines[str(prior_year)] = profile(window, history.flags.reindex(window.index), threshold, spreads)
    seam = continuity(levels, history.levels)

    comparisons = []
    material = [f"December seam: {name}" for name, values in seam.items() if values["material"]]
    enough = len(selected) >= assumptions["minimum_statistical_days"]
    families = defaultdict(Counter)
    if enough:
        references = [dict(metric_items(window, names)) for window in baselines.values()]
        for key, actual in metric_items(generated, names):
            family, series, metric, primary = key
            observed = [reference.get(key, np.nan) for reference in references]
            if not np.isfinite([actual, *observed]).all():
                material.append(f"Unavailable metric: {family} / {series} / {metric}")
                continue
            minimum, maximum = min(observed), max(observed)
            span = maximum - minimum
            pad = span * assumptions["historical_range_padding_fraction"]
            low, high = minimum - pad, maximum + pad
            outside = not low <= actual <= high
            severity = max(low - actual, actual - high)
            severe = primary and span > 0 and severity > span * assumptions["material_single_series_extra_range"]
            if severe:
                material.append(f"Severe primary deviation: {family} / {series} / {metric}")
            families[family]["checks"] += 1
            families[family]["outside"] += outside
            comparisons.append({"family": family, "series": series, "metric": metric, "actual": actual,
                                "observed_min": minimum, "observed_max": maximum, "lower": low, "upper": high,
                                "outside": outside, "severe": severe})
        for family, counts in families.items():
            if counts["outside"] / counts["checks"] > assumptions["material_family_outside_fraction"]:
                material.append(f"Family outside acceptance band: {family} ({counts['outside']}/{counts['checks']})")
    status = "material deviations" if material else "within protocol" if enough else "short window"
    return plain_json({"status": status, "material_deviations": material,
                       "start": start.isoformat(), "end": end.isoformat(), "comparisons": comparisons,
                       "families": dict(families), "generated": generated, "matched_history": baselines,
                       "continuity": seam, "shared_market_shock_days": int(flags.loc[str(year), "synthetic_market_shock"].sum())})


def render_report(comparison, manifest):
    generated = comparison["generated"]["series"]
    history = comparison["matched_history"]

    def percent(value):
        return f"{value:.2%}" if value is not None else "n/a"

    lines = [
        "# Synthetic freight validation", "",
        f"**Structural validation passed.** {manifest['freight_rows']:,} freight rows, {manifest['observation_days']} days, "
        f"{manifest['scenarios']} scenarios and {manifest['combined_freight_rows']:,} combined historical and extension rows.",
        "", f"Statistical window {comparison['start']} through {comparison['end']}. "
        f"Status **{comparison['status']}**. The simulation tagged {comparison['shared_market_shock_days']} shared market shock days.",
        "", "## Historical versus extension statistics", "",
        "Volatilities are standard deviations of daily log returns. The historical columns span the five matched calendar windows.", "",
        "| Series | Dates | Extension median | Historical medians | Extension daily vol | Historical daily vol | Extension extreme days |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, series in generated.items():
        medians = [window["series"][name]["level"]["median"] for window in history.values()]
        variations = [window["series"][name]["daily_log_return"]["sd"] for window in history.values()]
        vol = series["daily_log_return"]["sd"]
        ext = series["fixed_threshold_extreme_rate"]
        have_sd = all(value is not None for value in variations)
        hist_vol = f"{min(variations):.2%}–{max(variations):.2%}" if have_sd else "n/a"
        lines.append(f"| {name} | {comparison['generated']['dates']} | {series['level']['median']:.2f} | "
                     f"{min(medians):.2f}–{max(medians):.2f} | {percent(vol)} | {hist_vol} | {percent(ext)} |")
    lines += ["", "## Continuity from 31 December", "",
              "| Series | 31 December | 1 January | First log move | Historical max absolute log move | 7-day log move | 30-day log move |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for name, row in comparison["continuity"].items():
        lines.append(f"| {name} | {row['historical_close']:.3f} | {row['january_1_level']:.3f} | "
                     f"{row['first_day_log_return']:+.2%} | {row['historical_max_absolute_daily_log_return']:.2%} | "
                     f"{percent(row['first_7_days_log_return'])} | {percent(row['first_30_days_log_return'])} |")
    lines += ["", "## Acceptance-band findings", "", "| Family | Outside band | Checks |", "|---|---:|---:|"]
    for family, counts in sorted(comparison["families"].items()):
        lines.append(f"| {family} | {counts['outside']} | {counts['checks']} |")
    lines += ["", "[Full statistical comparison](statistical_comparison.json) · "
              "[Historical levels](historical_vs_extension.png) · [Continuity and returns](continuity_and_returns.png)"]
    if comparison["material_deviations"]:
        lines += ["", "The frozen protocol flags the following material findings.", ""]
        lines += [f"- {issue}" for issue in comparison["material_deviations"]]
    return "\n".join(lines) + "\n"


def validation_plots(output, levels, history):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    historical = history.levels
    boundary = historical.index[-1]
    merged = pd.concat([historical, levels])
    fig, (rates_ax, proxy_ax) = plt.subplots(2, 1, figsize=(11, 7), sharex=True, layout="constrained")
    colors = {"Capesize": "#8750A1", "Handymax": "#9C580E", "Panamax": "#176989", "Supramax": "#2F754A"}
    for vessel, color in colors.items():
        group = merged[[name for name in merged if f"/{vessel}/" in name]]
        rates_ax.plot(group.median(axis=1), label=vessel, color=color)
        rates_ax.fill_between(group.index, group.min(axis=1), group.max(axis=1), color=color, alpha=0.1)
    for proxy, color in zip(PROXIES, ("#176989", "#9C580E")):
        proxy_ax.plot(merged[proxy], label=proxy.split("_")[0].upper(), color=color, linewidth=1)
    for ax in (rates_ax, proxy_ax):
        ax.axvspan(boundary, merged.index[-1], color="#D5E2F4", alpha=0.5, zorder=-1)
        ax.legend(ncol=4, frameon=False, loc="upper right")
        ax.grid(alpha=0.16)
    rates_ax.set(title="Synthetic freight history and extension", ylabel="USD/DMT")
    proxy_ax.set(ylabel="Synthetic index points", xlabel="Shaded dates are generated by the extension")
    fig.savefig(output / "historical_vs_extension.png", dpi=145)
    plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    window = merged.loc[boundary - pd.Timedelta(days=61):boundary + pd.Timedelta(days=90)]
    normalized = window.div(merged.loc[boundary]).mul(100)
    for vessel, color in colors.items():
        group = normalized[[name for name in normalized if f"/{vessel}/" in name]]
        axes[0, 0].plot(group.median(axis=1), color=color, label=vessel, linewidth=1.3)
        axes[0, 0].fill_between(group.index, group.min(axis=1), group.max(axis=1), color=color, alpha=0.12)
    for proxy, color in zip(PROXIES, ("#176989", "#9C580E")):
        axes[0, 1].plot(normalized[proxy], label=proxy.split("_")[0].upper(), color=color)
    axes[0, 1].legend(frameon=False)
    axes[0, 0].legend(frameon=False, ncol=2, fontsize=8)
    axes[0, 0].set_title("Freight continuity by vessel class")
    axes[0, 1].set_title("Proxy continuity")
    for ax in axes[0, :]:
        ax.axvline(boundary, color="#444444", linestyle="--", linewidth=1)
        ax.set_ylabel("31 December close = 100")
        ax.tick_params(axis="x", rotation=25, labelsize=8)
        ax.grid(alpha=0.16)
    for ax, columns, title in ((axes[1, 0], list(historical.columns[2:]), "Daily freight log returns"),
                               (axes[1, 1], list(PROXIES), "Daily proxy log returns")):
        a = np.log(historical[columns]).diff().iloc[1:].to_numpy().ravel() * 100
        b = np.log(levels[columns]).diff().iloc[1:].to_numpy().ravel() * 100
        bins = np.histogram_bin_edges(np.r_[a, b], bins=50)
        ax.hist(a, bins=bins, density=True, histtype="step", label="2021–2025", color="#444444")
        if len(b):
            ax.hist(b, bins=bins, density=True, histtype="step", label="Extension", color="#176989")
        ax.set(title=title, xlabel="Log return × 100", ylabel="Density")
        ax.legend(frameon=False)
    fig.savefig(output / "continuity_and_returns.png", dpi=145)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--boundary", type=Path, default=BOUNDARY_PATH)
    parser.add_argument("--through", type=date.fromisoformat, help="Require this ledger cutoff.")
    parser.add_argument("--year", type=int, help="Statistical comparison year, defaults to the ledger's final year.")
    args = parser.parse_args()
    output = args.output_dir
    try:
        provider = SyntheticProvider.from_repository(args.config, args.boundary)
        manifest = read_json(output / MANIFEST_NAME)
        end = date.fromisoformat(manifest["last_observation_date"])
        if args.through is not None and args.through != end:
            raise ValueError("The manifest does not match the required cutoff.")
        csv_path = output / CSV_NAME
        if file_sha(csv_path) != manifest["csv_sha256"] or file_sha(output / CHECKPOINT_NAME) != manifest["checkpoint_sha256"]:
            raise ValueError("The CSV or checkpoint checksum differs from the generation manifest.")
        commits = read_commitments(output, provider, completed_day(provider.config["timezone"]))
        rows = read_observations(csv_path)
        if (any(day != end or c["csv_sha256"] != manifest["csv_sha256"] or c["freight_rows"] != len(rows)
                for day, c in commits) or commits[0][1]["levels"] != last_levels(rows, len(provider.scenarios))):
            raise ValueError("The checkpoint or manifest closing state differs from the CSV.")
        levels, flags = validate_observations(rows, provider, end)
        comparison = compare_statistics(levels, flags, provider, args.year or end.year)
        atomic_publish(output / "statistical_comparison.json", json_bytes(comparison))
        atomic_publish(output / "validation_report.md", render_report(comparison, manifest).encode("utf-8"))
        validation_plots(output, levels, provider.history)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"Validation stopped: {error}\n")
    print(f"Structure passed: {len(rows):,} rows for {len(levels)} complete days. "
          f"Statistical status: {comparison['status']}.")
    if comparison["material_deviations"]:
        for issue in comparison["material_deviations"]:
            print(f"  {issue}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
