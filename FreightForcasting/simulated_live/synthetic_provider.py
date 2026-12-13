"""Generate sequential synthetic daily observations from a frozen boundary."""

from datetime import date, timedelta
import math

import numpy as np

from .historical import innovation_pool, load_history
from .joint_freight import decode_legacy, encode_legacy
from .provider import (
    BOUNDARY_PATH, CONFIG_PATH, DAY, INDEX_TYPE, PROXIES, RATE, TARGET_TYPE, UNIT,
    UNRESOLVED, DailyBatch, canonical_json, object_sha, read_json, record_id,
)
from .statistics import annual_terms


SOURCE = "FreightIQ simulated market extension"
ASSUMPTIONS = "Synthetic research observation generated from a frozen historical boundary."


def published(value):
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Synthetic rates and proxies must be finite and positive.")
    rounded = f"{value:.6f}"
    if float(rounded) <= 0:
        raise ValueError("Synthetic rates and proxies must stay positive at storage precision.")
    return rounded


class SyntheticProvider:
    def __init__(self, config, boundary, historical):
        if np.__version__ != config["numpy_version"]:
            raise ValueError(f"Simulation requires NumPy {config['numpy_version']}.")
        self.config = config
        self.boundary = boundary
        self.config_sha = object_sha(config)
        self.boundary_sha = object_sha(boundary)
        self.version = config["version"]
        self.first_date = date.fromisoformat(config["first_observation_date"])
        self.scenarios = boundary["scenarios"]
        self.lineage = f"{self.version}:{self.config_sha}:{self.boundary_sha}"
        self.provenance = {
            "generator_version": self.version, "configuration_sha256": self.config_sha,
            "historical_boundary_sha256": self.boundary_sha, "generation_lineage": self.lineage,
            "target_data_type": TARGET_TYPE, "index_data_type": INDEX_TYPE,
        }
        if (self.config_sha != boundary["config_sha256"]
                or boundary["historical_inputs"] != config["historical_inputs"]
                or self.scenarios != historical.scenarios
                or boundary["column_order"] != list(historical.levels)
                or boundary["initial_state"]["last_date"] != (self.first_date - DAY).isoformat()):
            raise ValueError("The simulation configuration, history and boundary manifest disagree.")
        self.history = historical
        parameters = boundary["parameters"]
        self.pool = innovation_pool(historical, parameters)
        if object_sha(self.pool.tolist()) != boundary["innovation_pool_sha256"]:
            raise ValueError("The reconstructed historical innovation pool differs from the frozen pool.")
        self.proxy_eq = np.asarray(parameters["proxy_equilibrium"])
        self.proxy_ar = np.asarray(parameters["proxy_ar"])
        self.rate_eq = np.asarray(parameters["rate_equilibrium"])
        self.rate_ar = np.asarray(parameters["rate_ar"])
        self.exposures = np.asarray(parameters["rate_exposures"])
        self.joint = parameters.get("joint_legacy")
        if self.joint is not None:
            self.joint_equilibrium = np.asarray(self.joint["equilibrium"])
            self.joint_ar = np.asarray(self.joint["ar"])
            self.joint_exposures = np.asarray(self.joint["exposures"])
            self.cape_indices = [i for i, s in enumerate(self.scenarios) if s["key"][1] == "Capesize"]
            self.cape_innovations = parameters["capesize_innovations"]
        self.precision = np.asarray(boundary["proxy_shock_precision"])
        self.shock_threshold = boundary["proxy_shock_score_threshold"]
        self.block_days = config["innovation_block_days"]
        self.independent_share = config["independent_freight_innovation_variance_share"]
        if not 1 <= self.block_days <= len(self.pool) or not 0 <= self.independent_share <= 1:
            raise ValueError("Invalid innovation block size or independent variance share.")
        self.extremes = boundary["fixed_extreme_thresholds"]
        self.initial_levels = tuple(published(x) for x in historical.levels.iloc[-1])
        if tuple(published(x) for x in np.exp(boundary["initial_state"]["log_levels"])) != self.initial_levels:
            raise ValueError("The initial generator state disagrees with the historical close.")
        self.reset()

    @classmethod
    def from_repository(cls, config_path=CONFIG_PATH, boundary_path=BOUNDARY_PATH):
        config = read_json(config_path)
        return cls(config, read_json(boundary_path), load_history(config))

    def reset(self):
        self.last_date = self.first_date - DAY
        self.levels = self.initial_levels

    def restore(self, last_date, levels):
        """Restore a state already checked against the durable observation prefix."""
        if last_date < self.first_date or len(levels) != len(self.initial_levels):
            raise ValueError("Invalid checkpoint state date or dimensions.")
        if tuple(published(float(x)) for x in levels) != tuple(levels):
            raise ValueError("Invalid checkpoint state values.")
        self.last_date = last_date
        self.levels = tuple(levels)

    def _stream(self, date_key, stream_name):
        namespace = self.config.get("random_stream_namespace", self.version)
        seed = int(object_sha([namespace, self.config["master_seed"], date_key.isoformat(), stream_name]), 16)
        return np.random.Generator(np.random.PCG64(seed))

    def _innovations(self, assessment_date):
        offset = (assessment_date - self.first_date).days % self.block_days
        block_date = assessment_date - timedelta(days=offset)
        stream = self._stream(block_date, "joint-residual-block")
        index = int(stream.integers(len(self.pool) - self.block_days + 1)) + offset
        market = self.pool[index, :2]
        independent = np.array([
            self.pool[self._stream(assessment_date, scenario["scenario_id"]).integers(len(self.pool)), column]
            for column, scenario in enumerate(self.scenarios, start=2)
        ])
        rates = (math.sqrt(1 - self.independent_share) * self.pool[index, 2:]
                 + math.sqrt(self.independent_share) * independent)
        shock = bool(market @ self.precision @ market > self.shock_threshold)
        return market, rates, shock

    def _advance_rates(self, day, previous, yesterday, today, proxy_returns, noise):
        rates = (self.rate_eq @ today + self.rate_ar * (previous - self.rate_eq @ yesterday)
                 + self.exposures @ proxy_returns + noise)
        if self.joint is None:
            return rates
        cape = self.cape_innovations
        for index in self.cape_indices:
            rng = self._stream(day, f"cape-ar1/{self.scenarios[index]['scenario_id']}")
            shock = rng.choice([-1, 1]) * cape["shock_magnitude"] if rng.random() < cape["shock_probability"] else 0.0
            rates[index] += rng.normal(0, cape["noise_std"]) + shock - noise[index]
        indices = self.joint["indices"]
        premiums = self.joint["premiums"]
        previous_state = encode_legacy(previous[indices], premiums)
        state = (self.joint_equilibrium @ today + self.joint_ar @ (previous_state - self.joint_equilibrium @ yesterday)
                 + self.joint_exposures @ proxy_returns + noise[indices])
        rates[indices] = decode_legacy(state, premiums)
        return rates

    def next_day(self, assessment_date: date) -> DailyBatch:
        if assessment_date != self.last_date + DAY:
            raise ValueError(f"Expected the next assessment date after {self.last_date}.")
        previous_logs = np.log(np.asarray(self.levels, dtype=float))
        yesterday, today = annual_terms([self.last_date, assessment_date])
        proxy_noise, rate_noise, shock = self._innovations(assessment_date)
        proxy_logs = self.proxy_eq @ today + self.proxy_ar @ (previous_logs[:2] - self.proxy_eq @ yesterday) + proxy_noise
        proxy_levels = tuple(published(x) for x in np.exp(proxy_logs))
        proxy_returns = np.log(np.asarray(proxy_levels, dtype=float)) - previous_logs[:2]
        rate_logs = self._advance_rates(assessment_date, previous_logs[2:], yesterday, today, proxy_returns, rate_noise)
        rates = tuple(published(x) for x in np.exp(rate_logs))
        if self.joint is not None:
            legacy = self.joint["indices"]
            for coking, thermal in self.joint["premiums"]:
                if float(rates[legacy[coking]]) <= float(rates[legacy[thermal]]):
                    raise ValueError("The modeled coking premium disappeared at publication precision.")

        observations = []
        for scenario, rate, old_rate in zip(self.scenarios, rates, self.levels[2:]):
            route, vessel, commodity = scenario["key"]
            name = scenario["scenario_id"]
            threshold = self.extremes[name]
            daily_return = math.log(float(rate) / float(old_rate))
            extreme = abs(daily_return - threshold["median"]) > threshold["threshold"]
            payload = {
                **self.provenance, "scenario_identity": name, "observation_date": assessment_date.isoformat(),
                "synthetic_market_shock": shock, "origin_country": scenario["origin_country"],
                "destination_country": scenario["destination_country"],
            }
            observations.append({
                "assessment_date": assessment_date.isoformat(),
                "record_id": record_id(self.version, scenario["key"], assessment_date),
                **dict.fromkeys(UNRESOLVED, ""), "route_id": route, "vessel_class": vessel,
                "commodity": commodity, "origin_port": scenario["origin_port"],
                "destination_port": scenario["destination_port"], "route_distance_nm": scenario["route_distance_nm"],
                RATE: rate, **dict(zip(PROXIES, proxy_levels)), "rate_unit": UNIT,
                "target_data_type": TARGET_TYPE, "index_data_type": INDEX_TYPE,
                "extreme_flag": "t" if extreme else "f", "source_reference": SOURCE,
                "assumptions_notes": ASSUMPTIONS, "raw_payload": canonical_json(payload),
            })
        self.last_date = assessment_date
        self.levels = (*proxy_levels, *rates)
        return DailyBatch(assessment_date, tuple(observations))
