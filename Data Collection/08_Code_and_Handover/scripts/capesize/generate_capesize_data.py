"""Generate the approved Capesize research snapshot without changing its input."""

import argparse
import csv
import hashlib
import json
import platform
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "capesize_config.json"
CANONICAL = HERE.parent / "FreightIQ_Freight_Forecasting_2021_2025_Calibrated.csv"
MANIFEST = "generation_manifest.json"
KEY = ["route_id", "vessel_class", "commodity"]
DATE = "assessment_date"
RATE = "freight_rate_usd_per_tonne"
PROXIES = ["bdi_proxy_value", "bpi_proxy_value"]
UNRESOLVED = ["source_id", "lane_id", "imported_at"]
FLAG_METHOD = "Absolute daily log-return deviation > 3 × 1.4826 × MAD; first day false."


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def load_canonical(config):
    if sha256(CANONICAL) != config["canonical_sha256"]:
        raise ValueError("The calibrated CSV SHA-256 differs from the approved input.")
    return pd.read_csv(CANONICAL, dtype={name: str for name in PROXIES})


def shared_proxies(original, dates):
    proxies = original[[DATE, *PROXIES]].drop_duplicates().set_index(DATE).sort_index()
    if not proxies.index.is_unique or not proxies.index.equals(dates):
        raise ValueError("Canonical daily market proxies are missing or inconsistent.")
    if not np.isfinite(proxies.astype(float)).all().all() or (proxies.astype(float) <= 0).any().any():
        raise ValueError("Market proxies must be finite and positive.")
    return proxies


def extreme_flags(rates):
    returns = np.log(np.asarray(rates, dtype=float))
    returns = np.diff(returns)
    median = np.median(returns)
    deviations = np.abs(returns - median)
    return np.r_[False, deviations > 3 * 1.4826 * np.median(deviations)]


def generate(config, original):
    calendar = pd.date_range(config["start_date"], config["end_date"], freq=config["frequency"])
    dates = pd.Index(calendar.strftime("%Y-%m-%d"), name=DATE)
    proxies = shared_proxies(original, dates)
    p = config["generation_parameters"]
    beta = [p["market_sensitivity"][name] for name in ("bdi_beta", "bpi_beta")]
    market = np.log(proxies.astype(float)).diff().fillna(0).to_numpy() @ beta
    year_phase = (calendar.dayofyear - 1) / np.where(calendar.is_leap_year, 366, 365)
    results = []
    for scenario in config["scenarios"]:
        lane = scenario["trade_lane_route_id"]
        # Stable independent RNG streams, even if scenarios are reordered.
        stream_id = int.from_bytes(hashlib.sha256(lane.encode()).digest()[:4], "little")
        rng = np.random.default_rng(np.random.SeedSequence([config["random_seed"], stream_id]))
        equilibrium = np.log(scenario["base_rate_assumption"]) + p["seasonal_amplitude"] * np.sin(2 * np.pi * year_phase)
        shocks = (rng.random(len(dates)) < p["shock_probability"]) * rng.choice([-1, 1], len(dates)) * p["shock_magnitude"]
        innovations = market + rng.normal(0, p["noise_std"], len(dates)) + shocks
        log_rates = np.empty(len(dates))
        log_rates[0] = equilibrium[0]
        for i in range(1, len(dates)):
            log_rates[i] = equilibrium[i] + p["ar1_coefficient"] * (log_rates[i - 1] - equilibrium[i - 1]) + innovations[i]
        rates = np.exp(log_rates).round(6)
        flags = extreme_flags(rates)
        for i, day in enumerate(dates):
            metadata = {
                "generation_method": config["generation_method"],
                "trade_lane_route_id": lane,
                "origin_country": config["origin_country"],
                "destination_country": config["destination_country"],
                "vessel_dwt_tonnes": config["nominal_vessel_dwt_tonnes"],
                "cargo_quantity_tonnes": config["scenario_cargo_quantity_tonnes"],
                "cargo_utilization": config["cargo_utilization"],
                "equilibrium_anchor_usd_per_dmt": scenario["base_rate_assumption"],
                "shock_log_increment": float(shocks[i]) if i else 0.0,
                "extreme_flag_method": FLAG_METHOD,
                "feasibility_status": scenario["feasibility_status"],
            }
            results.append({
                DATE: day,
                "record_id": f"FIQ-CAPE-{lane}-{day.replace('-', '')}",
                **dict.fromkeys(UNRESOLVED, ""),
                "route_id": scenario["route_id"],
                "origin_port": config["origin_port"],
                "destination_port": scenario["destination_port"],
                "commodity": scenario["commodity"],
                "vessel_class": config["vessel_class"],
                RATE: f"{rates[i]:.6f}",
                "rate_unit": config["rate_unit"],
                "route_distance_nm": scenario["route_distance_nm"],
                **proxies.iloc[i].to_dict(),
                "target_data_type": config["target_data_type"],
                "index_data_type": config["index_data_type"],
                "extreme_flag": "t" if flags[i] else "f",
                "source_reference": config["source_reference"],
                "assumptions_notes": "Synthetic research candidate; assumed cargo and proxy distance; vessel-specific draft and historical fixtures unverified.",
                "raw_payload": json.dumps(metadata, sort_keys=True),
            })
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", action="store_true", help="Explicitly authorize writing the research artifacts.")
    parser.add_argument("--output-dir", type=Path, default=HERE)
    args = parser.parse_args()
    config = load_config()
    if not args.generate or not config["generation_approved"]:
        parser.error("Research generation requires --generate and an approved configuration.")
    output = args.output_dir / (config["dataset_name"] + ".csv")
    manifest = args.output_dir / MANIFEST
    if output.exists() or manifest.exists():
        parser.error("Output exists. Choose a fresh --output-dir.")
    original = load_canonical(config)
    rows = generate(config, original)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=original.columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with manifest.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump({
            "artifact_status": "research_csv_requires_database_resolution",
            "unresolved_database_columns": UNRESOLVED,
            "rows": len(rows),
            "columns": original.columns.tolist(),
            "scenario_count": len(config["scenarios"]),
            "csv_sha256": sha256(output),
            "config_sha256": sha256(CONFIG_PATH),
            "generator_sha256": sha256(Path(__file__)),
            "python": platform.python_version(),
            "packages": {"numpy": np.__version__, "pandas": pd.__version__},
            "assumptions": config,
            "model": "Stationary AR(1) deviations from log anchor plus annual sine; contemporaneous shared proxy log returns, Gaussian noise, and signed independent shocks. Initial rate equals anchor.",
        }, handle, indent=2)
        handle.write("\n")
    print(f"Generated {len(rows):,} research records. SHA-256 {sha256(output)}")


if __name__ == "__main__":
    main()
