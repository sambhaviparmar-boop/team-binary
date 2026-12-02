import json
from pathlib import Path

import numpy as np
import pandas as pd

# File paths
BASE_DIR = Path(__file__).resolve().parent

CONFIG_PATH = BASE_DIR / "capesize_config.json"

DATA_PATH = (
    BASE_DIR.parent
    / "FreightIQ_Freight_Forecasting_2021_2025_Calibrated.csv"
)

# Load configuration
with open(CONFIG_PATH, "r", encoding="utf-8") as file:
    config = json.load(file)

# Load existing dataset
df = pd.read_csv(DATA_PATH)

df["assessment_date"] = pd.to_datetime(df["assessment_date"])

df = df.sort_values("assessment_date")

print("Dataset Shape:", df.shape)

# Use only training-period data for parameter estimation
train = df[df["assessment_date"] < "2024-01-01"].copy()

print("Training Data Shape:", train.shape)

# Scenario columns
scenario_cols = [
    "route_id",
    "vessel_class",
    "commodity"
]

results = []

for scenario, group in train.groupby(scenario_cols):

    group = group.sort_values("assessment_date").copy()

    rates = group["freight_rate_usd_per_tonne"]

    log_rates = np.log(rates)

    log_returns = log_rates.diff().dropna()

    results.append({
        "route_id": scenario[0],
        "vessel_class": scenario[1],
        "commodity": scenario[2],
        "mean_rate": rates.mean(),
        "min_rate": rates.min(),
        "max_rate": rates.max(),
        "rate_std": rates.std(),
        "ar1_proxy": log_rates.autocorr(lag=1),
        "daily_volatility": log_returns.std(),
        "bdi_correlation": log_rates.corr(
            np.log(group["bdi_proxy_value"])
        ),
        "bpi_correlation": log_rates.corr(
            np.log(group["bpi_proxy_value"])
        )
    })

stats = pd.DataFrame(results)

print("\nSCENARIO-WISE STATISTICS\n")

print(stats.round(4).to_string(index=False))

print("\nOVERALL STATISTICS\n")

print(
    stats.select_dtypes(include="number")
    .mean()
    .round(4)
    .to_string()
)

print("\nADDITIONAL PARAMETER ANALYSIS\n")

panamax = train[
    train["vessel_class"] == "Panamax"
].copy()

additional_results = []

for scenario, group in panamax.groupby(scenario_cols):

    group = group.sort_values("assessment_date").copy()

    group["log_rate"] = np.log(
        group["freight_rate_usd_per_tonne"]
    )

    group["log_return"] = group["log_rate"].diff()

    group["bdi_return"] = np.log(
        group["bdi_proxy_value"]
    ).diff()

    group["bpi_return"] = np.log(
        group["bpi_proxy_value"]
    ).diff()

    group["month"] = group["assessment_date"].dt.month

    returns = group["log_return"].dropna()

    median = returns.median()

    mad = np.median(np.abs(returns - median))

    robust_sigma = 1.4826 * mad

    shocks = returns[
        np.abs(returns - median) > 3 * robust_sigma
    ]

    monthly_means = group.groupby("month")[
        "log_rate"
    ].mean()

    seasonal_amplitude = (
        monthly_means.max() - monthly_means.min()
    ) / 2

    additional_results.append({
        "route_id": scenario[0],
        "commodity": scenario[2],

        "bdi_return_corr": group["log_return"].corr(
            group["bdi_return"]
        ),

        "bpi_return_corr": group["log_return"].corr(
            group["bpi_return"]
        ),

        "seasonal_amplitude_proxy": seasonal_amplitude,

        "shock_probability": len(shocks) / len(returns),

        "avg_shock_magnitude": shocks.abs().mean()
    })

additional_stats = pd.DataFrame(additional_results)

print(additional_stats.round(4).to_string(index=False))

print("\nAVERAGE PANAMAX PARAMETERS\n")

print(
    additional_stats
    .select_dtypes(include="number")
    .mean()
    .round(4)
    .to_string()
)

print("\nMARKET SENSITIVITY ANALYSIS\n")

sensitivity_results = []

for scenario, group in panamax.groupby(scenario_cols):

    group = group.sort_values("assessment_date").copy()

    group["log_rate"] = np.log(
        group["freight_rate_usd_per_tonne"]
    )

    group["log_return"] = group["log_rate"].diff()

    group["bdi_return"] = np.log(
        group["bdi_proxy_value"]
    ).diff()

    group["bpi_return"] = np.log(
        group["bpi_proxy_value"]
    ).diff()

    group = group.dropna(
        subset=[
            "log_return",
            "bdi_return",
            "bpi_return"
        ]
    )

    X = group[
        ["bdi_return", "bpi_return"]
    ].to_numpy()

    X = np.column_stack([
        np.ones(len(X)),
        X
    ])

    y = group["log_return"].to_numpy()

    coefficients = np.linalg.lstsq(
        X, y, rcond=None
    )[0]

    residuals = y - X @ coefficients

    sensitivity_results.append({
        "route_id": scenario[0],
        "commodity": scenario[2],
        "intercept": coefficients[0],
        "bdi_beta": coefficients[1],
        "bpi_beta": coefficients[2],
        "residual_std": residuals.std(ddof=3)
    })

sensitivity_stats = pd.DataFrame(
    sensitivity_results
)

print(
    sensitivity_stats.round(6)
    .to_string(index=False)
)

print("\nAVERAGE MARKET SENSITIVITY\n")

print(
    sensitivity_stats
    .select_dtypes(include="number")
    .mean()
    .round(6)
    .to_string()
)