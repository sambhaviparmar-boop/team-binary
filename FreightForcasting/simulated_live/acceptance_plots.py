"""Render the Phase 2.2 ensemble and bootstrap sensitivity figures."""

import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np

from .acceptance_review import OUTPUT
from .provider import read_json

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch


COMMON_COLOR = "#15647C"
CANONICAL_COLOR = "#B54122"
SUPPORT_COLOR = "#B7D8CA"
HISTORICAL_COLOR = "#41414C"
HANDYMAX = "AUS-HYD-HLD/Handymax/thermal_coal"


def ensemble_plot(directory):
    summary = read_json(directory / "ensemble_summary.json")
    with (directory / "ensemble_all_seeds.jsonl").open(encoding="utf-8") as handle:
        paths = [json.loads(line) for line in handle]
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.4), layout="constrained")
    fig.suptitle("Frozen V2 diagnostic ensemble", fontsize=16, fontweight="bold")
    hist = summary["persistence_breach_count_distribution"]
    axes[0, 0].bar(np.arange(15), [hist.get(str(i), 0) for i in range(15)], color=COMMON_COLOR)
    canon = summary["canonical_release"]["outside_by_family"]["level persistence"]
    axes[0, 0].axvline(canon, color=CANONICAL_COLOR, linewidth=2)
    axes[0, 0].set(title="Original level-persistence screen", xlabel="Series outside original band", ylabel="Paths",
                   xticks=np.arange(0, 15, 2))
    metrics = (("common_log_sd", "Common thermal log-level SD", "Log-rate SD"),
               ("common_detrended_log_sd", "Common thermal detrended SD", "Detrended log-rate SD"),
               ("common_acf_30", "Common thermal level persistence", "Lag-30 log-level ACF"))
    for ax, (key, title, xlabel) in zip(axes.flat[1:], metrics):
        historical = summary["historical_windows"]
        support = [row[key] for row in historical["rolling_month_start"].values()]
        ax.axvspan(min(support), max(support), color=SUPPORT_COLOR, alpha=.6)
        ax.hist([p["multiscale"][key] for p in paths], bins=20, color=COMMON_COLOR, alpha=.82)
        for row in historical["matched"].values():
            ax.axvline(row[key], color=HISTORICAL_COLOR, linestyle=":", linewidth=1)
        ax.axvline(summary["ensemble_multiscale_distributions"][key]["canonical"], color=CANONICAL_COLOR, linewidth=2)
        ax.set(title=title, xlabel=xlabel, ylabel="Paths")
    fig.legend(handles=[
        Patch(facecolor=COMMON_COLOR, label="256 diagnostic paths"),
        Line2D([0], [0], color=CANONICAL_COLOR, lw=2, label="Canonical V2"),
        Line2D([0], [0], color=HISTORICAL_COLOR, linestyle=":", label="Five matched historical windows"),
        Patch(facecolor=SUPPORT_COLOR, label="Overlapping historical rolling support"),
    ], loc="outside lower center", ncol=4, frameon=False, fontsize=9)
    fig.savefig(directory / "ensemble_diagnostics.png", dpi=150)
    plt.close(fig)


def bootstrap_plot(directory):
    result = read_json(directory / "bootstrap_sensitivity.json")["windows"]
    summary = read_json(directory / "ensemble_summary.json")
    entry = next(row for row in summary["original_catalog"] if row["series"] == HANDYMAX and row["family"] == "level persistence")
    labels = list(result)
    axis_labels = ["Canonical V2" if label == "canonical_v2" else label for label in labels]
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 4), sharey=True, sharex=True, layout="constrained")
    fig.suptitle("Haldia Handymax thermal lag-1 ACF sensitivity", fontsize=15, fontweight="bold")
    for ax, block in zip(axes, ("14", "28", "56")):
        ax.axvspan(entry["lower"], entry["upper"], color=SUPPORT_COLOR, alpha=.55)
        for i, label in enumerate(labels):
            row = result[label]
            for method, dy, color in (("moving", -.12, COMMON_COLOR), ("stationary", .12, CANONICAL_COLOR)):
                interval = row["intervals"][method][block][HANDYMAX]
                ax.hlines(i + dy, *interval, color=color, linewidth=2)
            ax.scatter(row["acf1"][HANDYMAX], i, marker="D", color=HISTORICAL_COLOR, s=19, zorder=3)
        ax.set_title(f"{block}-day blocks")
        ax.set_xlabel("Lag-1 raw-level ACF")
        ax.grid(axis="x", alpha=.15)
    axes[0].set_yticks(np.arange(len(labels)), axis_labels)
    axes[0].invert_yaxis()
    fig.legend(handles=[
        Line2D([0], [0], color=COMMON_COLOR, label="Moving paired-block 95% range"),
        Line2D([0], [0], color=CANONICAL_COLOR, label="Stationary paired-block 95% range"),
        Line2D([0], [0], color=HISTORICAL_COLOR, marker="D", ls="none", label="Observed ACF"),
        Patch(facecolor=SUPPORT_COLOR, label="Original screen band"),
    ], loc="outside lower center", ncol=4, frameon=False, fontsize=9)
    fig.savefig(directory / "bootstrap_uncertainty.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    ensemble_plot(args.output_dir)
    bootstrap_plot(args.output_dir)


if __name__ == "__main__":
    main()
