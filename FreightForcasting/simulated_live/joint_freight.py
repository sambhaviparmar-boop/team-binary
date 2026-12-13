"""Joint log-rate dynamics for the original eight FreightIQ scenarios."""

import numpy as np


def legacy_layout(scenarios):
    keys = [tuple(scenario["key"]) for scenario in scenarios]
    legacy = [i for i, key in enumerate(keys) if key[1] != "Capesize"]
    legacy_keys = [keys[i] for i in legacy]
    premiums = []
    for i, (route, vessel, commodity) in enumerate(legacy_keys):
        if commodity == "coking_coal":
            premiums.append((i, legacy_keys.index((route, vessel, "thermal_coal"))))
    return legacy, premiums


def encode_legacy(log_rates, premiums):
    state = log_rates.copy()
    for coking, thermal in premiums:
        premium = log_rates[..., coking] - log_rates[..., thermal]
        if (premium <= 0).any():
            raise ValueError("The fitted positive premium requires paired historical coking rates above thermal rates.")
        state[..., coking] = np.log(premium)
    return state


def decode_legacy(state, premiums):
    levels = state.copy()
    for coking, thermal in premiums:
        levels[coking] = state[thermal] + np.exp(state[coking])
    return levels


def fit_joint_freight(logs, seasonal, scenarios):
    legacy, premiums = legacy_layout(scenarios)
    state = encode_legacy(logs[:, 2:][:, legacy], premiums)
    equilibrium = np.linalg.lstsq(seasonal, state, rcond=None)[0].T
    deviation = state - seasonal @ equilibrium.T
    proxy_returns = np.diff(logs[:, :2], axis=0)
    coefficients = np.linalg.lstsq(np.column_stack((deviation[:-1], proxy_returns)), deviation[1:], rcond=None)[0].T
    ar = coefficients[:, :len(legacy)]
    if np.max(np.abs(np.linalg.eigvals(ar))) >= 1:
        raise ValueError("Historical joint freight fit is unstable.")
    return {
        "indices": legacy, "premiums": premiums, "equilibrium": equilibrium.tolist(),
        "ar": ar.tolist(), "exposures": coefficients[:, len(legacy):].tolist(),
    }


def joint_residuals(logs, seasonal, joint):
    state = encode_legacy(logs[:, 2:][:, joint["indices"]], joint["premiums"])
    deviation = state - seasonal @ np.asarray(joint["equilibrium"]).T
    return (deviation[1:] - deviation[:-1] @ np.asarray(joint["ar"]).T
            - np.diff(logs[:, :2], axis=0) @ np.asarray(joint["exposures"]).T)


def separate_common_level(logs, seasonal, years, joint, method):
    """Fit one thermal freight common mode while preserving the v2 contrasts."""
    state = encode_legacy(logs[:, 2:][:, joint["indices"]], joint["premiums"])
    components = np.ones(state.shape[1])
    components[[coking for coking, _ in joint["premiums"]]] = 0
    weights = components / components.sum()
    common = state @ weights
    labels, year_index = np.unique(years, return_inverse=True)
    year_dummies = np.eye(len(labels))[year_index]
    design = np.column_stack((seasonal[:, 1:], year_dummies))
    harmonic_sin, harmonic_cos, *intercepts = np.linalg.lstsq(design, common, rcond=None)[0]
    harmonic = np.asarray([harmonic_sin, harmonic_cos])
    residual = common - seasonal[:, 1:] @ harmonic - np.asarray(intercepts)[year_index]
    exposures = np.asarray(joint["exposures"])
    proxy_exposure = weights @ exposures
    if method == "within_year_ar1":
        same_year = years[1:] == years[:-1]
        earlier = residual[:-1][same_year]
        later = residual[1:][same_year] - np.diff(logs[:, :2], axis=0)[same_year] @ proxy_exposure
        rho = float((earlier @ later) / (earlier @ earlier))
    elif method == "within_year_variogram":
        moments = {}
        for lag in (30, 90):
            changes = (residual[lag:] - residual[:-lag])[years[lag:] == years[:-lag]]
            moments[lag] = float(np.mean(changes ** 2))
        if moments[30] <= 0:
            raise ValueError("The common variogram has no positive 30-day second moment.")
        ratio = moments[90] / moments[30]
        if not 1 < ratio < 3:
            raise ValueError(f"No stationary positive AR(1) root fits the common variogram ratio {ratio:.4f}.")
        rho = ((np.sqrt(4 * ratio - 3) - 1) / 2) ** (1 / 30)
    else:
        raise ValueError(f"Unknown legacy common-mode estimator: {method}.")
    equilibrium = np.asarray(joint["equilibrium"])
    ar = np.asarray(joint["ar"])
    common_equilibrium = np.asarray([intercepts[-1], *harmonic])
    adjusted_equilibrium = equilibrium + np.outer(components, common_equilibrium - weights @ equilibrium)
    adjusted_ar = ar + np.outer(components, rho * weights - weights @ ar)
    if not 0 < rho < 1 or np.max(np.abs(np.linalg.eigvals(adjusted_ar))) >= 1:
        raise ValueError("The separated legacy freight dynamics are unstable.")
    return {
        **joint, "equilibrium": adjusted_equilibrium.tolist(), "ar": adjusted_ar.tolist(),
        "common_level": {"method": method, "rho": float(rho), "projection": components.tolist(),
                         "equilibrium": common_equilibrium.tolist(),
                         "historical_intercepts": dict(zip(map(str, labels), map(float, intercepts)))},
    }


def historical_common_offset(years, common):
    """Remove estimation-period regime offsets from the residual innovation pool."""
    offsets = np.asarray([common["historical_intercepts"][str(year)] - common["equilibrium"][0] for year in years])
    return np.outer(offsets[1:] - common["rho"] * offsets[:-1], common["projection"])
