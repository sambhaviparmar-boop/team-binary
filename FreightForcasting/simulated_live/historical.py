"""Analyze the approved freight inputs and freeze the December boundary."""

import argparse
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd

from .joint_freight import fit_joint_freight, historical_common_offset, joint_residuals, separate_common_level
from .provider import (
    BOUNDARY_PATH, CONFIG_PATH, DAY, PROXIES, RATE, ROOT, SCENARIO_COLUMNS,
    file_sha, object_sha, read_json, scenario_id,
)
from .statistics import annual_terms, plain_json, profile, spread_pairs


@dataclass(frozen=True)
class History:
    levels: pd.DataFrame
    flags: pd.DataFrame
    scenarios: list[dict]


def load_history(config) -> History:
    frames = []
    for relative_path, expected in config["historical_inputs"].items():
        path = ROOT / relative_path
        if file_sha(path) != expected:
            raise ValueError(f"Historical input SHA-256 mismatch: {relative_path}")
        frames.append(pd.read_csv(path, dtype=str, keep_default_na=False).assign(historical_file=relative_path))
    observations = pd.concat(frames, ignore_index=True)
    observations["assessment_date"] = pd.to_datetime(observations["assessment_date"], format="%Y-%m-%d")
    dates = pd.date_range(config["historical_start"], config["historical_end"], name="assessment_date")
    observations[[RATE, *PROXIES]] = observations[[RATE, *PROXIES]].astype(float)
    values = observations[[RATE, *PROXIES]].to_numpy()
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("Historical rates and proxies must be finite and positive.")
    if observations.duplicated(["assessment_date", "record_id"]).any():
        raise ValueError("Historical observation IDs repeat within a date.")
    proxies = observations[["assessment_date", *PROXIES]].drop_duplicates().set_index("assessment_date").sort_index()
    if not proxies.index.equals(dates):
        raise ValueError("Historical files must agree on one complete daily proxy pair.")

    scenarios = []
    rates, flags = {}, {}
    for key, group in observations.groupby(list(SCENARIO_COLUMNS), sort=True):
        name = scenario_id(key)
        group = group.set_index("assessment_date").sort_index()
        if not group.index.equals(dates):
            raise ValueError(f"Incomplete or repeated daily history for {name}.")
        rates[name] = group[RATE]
        flags[name] = group["extreme_flag"].map({"t": True, "f": False})
        metadata = ["origin_port", "destination_port", "route_distance_nm", "historical_file"]
        if not group[metadata].nunique().eq(1).all() or flags[name].isna().any():
            raise ValueError(f"Inconsistent scenario metadata for {name}.")
        close = group.iloc[-1]
        payload = json.loads(close["raw_payload"])
        anchor = payload.get("equilibrium_anchor_usd_per_dmt")
        if anchor is None:
            match = re.search(r"Baseline ([\d.]+) USD/DMT", close["assumptions_notes"])
            if match is None:
                raise ValueError(f"Missing documented historical anchor for {name}.")
            anchor = float(match[1])
        scenarios.append({
            "key": list(key), "scenario_id": name, "historical_rows": len(group),
            **{field: close[field] for field in metadata},
            "closing_rate_usd_dmt": close[RATE], "historical_anchor_usd_dmt": anchor,
            "origin_country": payload["origin_country"], "destination_country": payload["destination_country"],
            "historical_lane_reference": payload.get("trade_lane_route_id"),
            "vessel_dwt_tonnes": int(payload["vessel_dwt_tonnes"]),
            "cargo_quantity_tonnes": int(payload["cargo_quantity_tonnes"]),
        })
    if len(scenarios) != 12 or len(observations) != 21912:
        raise ValueError("Expected twelve scenarios and 21,912 historical observations.")
    return History(pd.concat([proxies, pd.DataFrame(rates)], axis=1), pd.DataFrame(flags), scenarios)


def thresholds_for(history, multiplier):
    returns = np.log(history.levels).diff().iloc[1:]
    center = returns.median()
    scales = (returns - center).abs().median() * (1.4826 * multiplier)
    return {name: {"median": center[name], "threshold": scales[name]} for name in returns}


def fit_parameters(history, config):
    log_levels = np.log(history.levels).to_numpy()
    seasonal = annual_terms(history.levels.index)
    proxy_eq = np.linalg.lstsq(seasonal, log_levels[:, :2], rcond=None)[0].T
    proxy_deviation = log_levels[:, :2] - seasonal @ proxy_eq.T
    proxy_ar = np.linalg.lstsq(proxy_deviation[:-1], proxy_deviation[1:], rcond=None)[0].T
    if np.max(np.abs(np.linalg.eigvals(proxy_ar))) >= 1:
        raise ValueError("Historical proxy fit is unstable.")
    cape_path = ROOT / next(name for name in config["historical_inputs"] if "/capesize/" in name)
    cape_spec = cape_path.with_name("capesize_config.json")
    if file_sha(cape_spec) != config["capesize_config_sha256"]:
        raise ValueError("Historical Capesize configuration SHA-256 mismatch.")
    cape = read_json(cape_spec)["generation_parameters"]
    rate_eq, rate_ar, exposures = [], [], []
    proxy_returns = np.diff(log_levels[:, :2], axis=0)
    for column, scenario in zip(log_levels[:, 2:].T, history.scenarios):
        if scenario["key"][1] == "Capesize":
            rate_eq.append([np.log(scenario["historical_anchor_usd_dmt"]), cape["seasonal_amplitude"], 0.0])
            rate_ar.append(cape["ar1_coefficient"])
            exposures.append([cape["market_sensitivity"][k] for k in ("bdi_beta", "bpi_beta")])
            continue
        eq = np.linalg.lstsq(seasonal, column, rcond=None)[0]
        deviation = column - seasonal @ eq
        predictors = np.column_stack((deviation[:-1], proxy_returns))
        ar, bdi, bpi = np.linalg.lstsq(predictors, deviation[1:], rcond=None)[0]
        if abs(ar) >= 1:
            raise ValueError(f"Unstable historical fit for {scenario['scenario_id']}.")
        rate_eq.append(eq.tolist())
        rate_ar.append(ar)
        exposures.append([bdi, bpi])
    parameters = {"proxy_equilibrium": proxy_eq.tolist(), "proxy_ar": proxy_ar.tolist(),
                  "rate_equilibrium": rate_eq, "rate_ar": rate_ar, "rate_exposures": exposures}
    if config.get("freight_process") == "joint_legacy_with_capesize_ar1":
        joint = fit_joint_freight(log_levels, seasonal, history.scenarios)
        if "legacy_common_process" in config:
            joint = separate_common_level(log_levels, seasonal, history.levels.index.year.to_numpy(),
                                          joint, config["legacy_common_process"])
        parameters["joint_legacy"] = joint
        parameters["capesize_innovations"] = {name: cape[name] for name in ("noise_std", "shock_probability", "shock_magnitude")}
    return plain_json(parameters)


def innovation_pool(history, parameters):
    logs = np.log(history.levels).to_numpy()
    seasonal = annual_terms(history.levels.index)
    proxy_eq = seasonal @ np.asarray(parameters["proxy_equilibrium"]).T
    proxy_dev = logs[:, :2] - proxy_eq
    e_proxy = proxy_dev[1:] - proxy_dev[:-1] @ np.asarray(parameters["proxy_ar"]).T
    rate_eq = seasonal @ np.asarray(parameters["rate_equilibrium"]).T
    rate_dev = logs[:, 2:] - rate_eq
    e_rate = (rate_dev[1:] - rate_dev[:-1] * np.asarray(parameters["rate_ar"])
              - np.diff(logs[:, :2], axis=0) @ np.asarray(parameters["rate_exposures"]).T)
    joint = parameters.get("joint_legacy")
    if joint is not None:
        residuals = joint_residuals(logs, seasonal, joint)
        if "common_level" in joint:
            residuals -= historical_common_offset(history.levels.index.year, joint["common_level"])
        e_rate[:, joint["indices"]] = residuals
    pool = np.column_stack((e_proxy, e_rate))
    centered = pool - pool.mean(axis=0)
    return np.round(centered, decimals=12) if joint is not None else centered


def build_boundary(config, history):
    close = history.levels.iloc[-1]
    first_date = date.fromisoformat(config["first_observation_date"])
    if first_date - DAY != close.name.date():
        raise ValueError("The simulation must start one day after the historical close.")
    thresholds = thresholds_for(history, config["extreme_mad_multiplier"])
    parameters = fit_parameters(history, config)
    pool = innovation_pool(history, parameters)
    proxy_covariance = np.cov(pool[:, :2], rowvar=False)
    precision = np.linalg.inv(proxy_covariance)
    shock_scores = np.einsum("ij,jk,ik->i", pool[:, :2], precision, pool[:, :2])
    return plain_json({
        "schema_version": 1, "config_sha256": object_sha(config),
        "historical_inputs": config["historical_inputs"],
        "historical_date_coverage": [config["historical_start"], config["historical_end"]],
        "historical_observations": sum(s["historical_rows"] for s in history.scenarios),
        "historical_days": len(history.levels), "scenarios": history.scenarios,
        "closing_proxies": {p: close[p] for p in PROXIES},
        "column_order": list(history.levels),
        "initial_state": {"last_date": close.name.date().isoformat(), "log_levels": np.log(close).tolist()},
        "parameters": parameters, "fixed_extreme_thresholds": thresholds,
        "innovation_pool_sha256": object_sha(pool.tolist()),
        "proxy_innovation_covariance": proxy_covariance.tolist(),
        "proxy_shock_precision": precision.tolist(),
        "proxy_shock_score_threshold": np.quantile(shock_scores, config["market_shock_percentile"]),
        "historical_statistics": profile(history.levels, history.flags, thresholds, spread_pairs(history.scenarios)),
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-boundary", action="store_true", required=True)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--boundary", type=Path, default=BOUNDARY_PATH)
    args = parser.parse_args()
    config = read_json(args.config)
    boundary = build_boundary(config, load_history(config))
    with args.boundary.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(boundary, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(f"Historical boundary: {boundary['historical_observations']:,} observations, "
          f"{len(boundary['scenarios'])} scenarios. Content SHA-256 {object_sha(boundary)}")


if __name__ == "__main__":
    main()
