"""Data-only profiles for the historical boundary and validation report."""

import numpy as np
import pandas as pd

from .provider import PROXIES, scenario_id


def annual_terms(dates):
    dates = pd.DatetimeIndex(dates)
    year_days = np.where(dates.is_leap_year, 366, 365)
    phase = 2 * np.pi * (dates.dayofyear.to_numpy() - 1) / year_days
    return np.column_stack((np.ones(len(dates)), np.sin(phase), np.cos(phase)))


def distribution(series):
    return {
        "mean": series.mean(), "median": series.median(), "min": series.min(),
        "max": series.max(), "sd": series.std(),
        **{f"p{p:02d}": series.quantile(p / 100) for p in (1, 5, 25, 75, 95, 99)},
    }


def autocorrelation(series, lag=1):
    return series.autocorr(lag) if len(series) >= lag + 2 else float("nan")


def profile(levels, flags, thresholds, spreads, previous=None):
    """Describe a window using only its levels and optional previous close."""
    log_levels = np.log(levels)
    daily = log_levels.diff()
    if previous is not None:
        daily.iloc[0] = log_levels.iloc[0] - np.log(previous)
    weekly = log_levels.diff(7)
    rolling = daily.rolling(30).std()
    daily_corr = daily.corr()
    result = {"dates": len(levels), "series": {}, "scenario_spreads": {}}
    for name in levels:
        d = daily[name].dropna()
        fixed = (d - thresholds[name]["median"]).abs() > thresholds[name]["threshold"]
        volatility = rolling[name].dropna()
        monthly = (log_levels[name].groupby(levels.index.month).mean() - log_levels[name].mean())
        result["series"][name] = {
            "level": distribution(levels[name]),
            "daily_log_return": distribution(d),
            "weekly_log_return": distribution(weekly[name].dropna()),
            "rolling_30d_volatility": distribution(volatility),
            "level_autocorrelation_1d": autocorrelation(levels[name]),
            "level_autocorrelation_7d": autocorrelation(levels[name], 7),
            "return_autocorrelation_1d": autocorrelation(d),
            "absolute_return_autocorrelation_1d": autocorrelation(d.abs()),
            "monthly_log_level_vs_window_mean": {str(k): v for k, v in monthly.items()},
            "fixed_threshold_extreme_rate": fixed.mean(),
            "reported_extreme_rate": flags[name].reindex(d.index).mean() if name in flags else None,
            "proxy_return_correlations": {p: daily_corr.at[name, p] for p in PROXIES if p != name},
        }
    for left, right, relationship in spreads:
        diff = levels[left] - levels[right]
        result["scenario_spreads"][f"{left} | {right}"] = {
            "relationship": relationship,
            "spread_usd_dmt": distribution(diff),
            "rate_ratio": distribution(levels[left] / levels[right]),
            "left_above_right_fraction": (diff > 0).mean(),
            "return_correlation": daily_corr.at[left, right],
        }
    result["level_correlations"] = levels.corr().to_dict()
    result["daily_return_correlations"] = daily_corr.to_dict()
    return result


def spread_pairs(scenarios):
    keys = [tuple(scenario["key"]) for scenario in scenarios]
    dimensions = ("destination", "vessel_class", "commodity")
    pairs = []
    for index, left in enumerate(keys):
        for right in keys[index + 1:]:
            changed = [dimension for a, b, dimension in zip(left, right, dimensions) if a != b]
            if len(changed) == 1:
                pairs.append((scenario_id(left), scenario_id(right), changed[0]))
    return pairs


def plain_json(value):
    """Use null for diagnostics that cannot be estimated in short windows."""
    if isinstance(value, dict):
        return {key: plain_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain_json(item) for item in value]
    if isinstance(value, (float, np.floating)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value
