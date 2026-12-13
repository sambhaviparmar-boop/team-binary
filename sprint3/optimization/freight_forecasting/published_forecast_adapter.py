"""Consume verified calibrated publications without running historical inference."""

from dataclasses import dataclass, fields
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import re
from typing import ClassVar
from uuid import UUID

from FreightForcasting.simulated_live.automation.config import LOCAL_ZONE
from FreightForcasting.simulated_live.database.forecast_projection import ForecastProjection
from FreightForcasting.simulated_live.forecast_contract import DataSource, RESEARCH_ONLY
from FreightForcasting.simulated_live.inference import (
    CALIBRATION_SHA, CALIBRATION_VERSION, MODEL_SHA, MODEL_VERSION,
)
from FreightForcasting.simulated_live.provider import object_sha
from sprint3.optimization.cargo_request.schemas import ForecastQuantiles


def _aware(value):
    return isinstance(value, datetime) and value.utcoffset() is not None


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


@dataclass(frozen=True, slots=True)
class PublishedForecast:
    forecast_id: str
    scenario_id: str
    route_id: str
    vessel_class: str
    commodity: str
    origin_port: str
    destination_port: str
    forecast_origin: date
    observation_cutoff: date
    target_date: date
    horizon_days: int
    q10: Decimal
    q50: Decimal
    q90: Decimal
    currency: str
    freight_rate_unit: str
    model_version: str
    model_checksum: str
    calibration_version: int
    calibration_checksum: str
    input_snapshot_checksum: str
    manifest_sha256: str
    publication_run_id: UUID
    available_at: datetime
    availability_basis: str
    generated_at_utc: datetime
    raw_quantile_crossing: bool
    forecast_status: str
    data_source_classification: str
    data_provider_version: str
    execution_kind: str

    raw_endpoints_available: ClassVar[bool] = False

    def __post_init__(self):
        if any(not isinstance(value, str) or not value.strip() for value in (
            *self.scenario, self.origin_port, self.destination_port, self.data_provider_version,
            self.execution_kind,
        )):
            raise ValueError("Publication scenario, ports or source provenance is incomplete.")
        if self.scenario_id != "/".join(self.scenario):
            raise ValueError("Publication scenario identity does not match its scenario key.")
        if (
            any(type(value) is not date for value in (
                self.forecast_origin, self.observation_cutoff, self.target_date,
            ))
            or type(self.horizon_days) is not int
            or self.horizon_days not in (30, 60)
            or self.observation_cutoff != self.forecast_origin - timedelta(days=1)
            or self.target_date != self.forecast_origin + timedelta(days=self.horizon_days)
        ):
            raise ValueError("Publication origin, cutoff, target or horizon is inconsistent.")
        if self.currency != "USD" or any(
            not isinstance(value, Decimal) for value in (self.q10, self.q50, self.q90)
        ):
            raise ValueError("Publication rates must be exact USD Decimal values.")
        ForecastQuantiles(self.q10, self.q50, self.q90, self.freight_rate_unit)
        if (self.model_version, self.model_checksum) != (MODEL_VERSION, MODEL_SHA):
            raise ValueError("Publication model does not match the frozen model.")
        if type(self.calibration_version) is not int or (
            self.calibration_version, self.calibration_checksum
        ) != (CALIBRATION_VERSION, CALIBRATION_SHA):
            raise ValueError("Publication calibration does not match the frozen calibration.")
        if (
            not _digest(self.input_snapshot_checksum)
            or not _digest(self.manifest_sha256)
            or not isinstance(self.publication_run_id, UUID)
            or self.forecast_status != RESEARCH_ONLY
            or self.data_source_classification != DataSource.OFFLINE.value
            or type(self.raw_quantile_crossing) is not bool
        ):
            raise ValueError("Publication hashes, run identity or research provenance is invalid.")
        if (
            self.availability_basis not in ("original_run_completed", "recovery_run_completed")
            or not _aware(self.available_at)
            or not _aware(self.generated_at_utc)
            or self.generated_at_utc > self.available_at
        ):
            raise ValueError("Publication availability evidence is invalid.")
        expected_id = "FIQ-FORECAST-" + object_sha([
            self.data_source_classification, self.data_provider_version,
            self.forecast_origin.isoformat(), self.observation_cutoff.isoformat(),
            self.input_snapshot_checksum, self.model_checksum, self.calibration_checksum,
            self.scenario_id, self.horizon_days,
        ])
        if self.forecast_id != expected_id:
            raise ValueError("Publication forecast ID differs from its sealed identity.")

    @property
    def scenario(self):
        return self.route_id, self.vessel_class, self.commodity

    @property
    def as_of_date(self):
        return self.forecast_origin

    @property
    def latest_observation_date(self):
        return self.observation_cutoff

    @property
    def q10_calibrated(self):
        return self.q10

    @property
    def q90_calibrated(self):
        return self.q90

    @property
    def rate_unit(self):
        return self.freight_rate_unit

    @property
    def model_identifier(self):
        return self.model_version

    @property
    def model_sha256(self):
        return self.model_checksum

    @property
    def observation_source(self):
        return self.data_source_classification

    def recommendation_evidence(self):
        evidence = {}
        for field in fields(self):
            value = getattr(self, field.name)
            if isinstance(value, (date, datetime)):
                value = value.isoformat()
            elif isinstance(value, (Decimal, UUID)):
                value = str(value)
            evidence[field.name] = value
        evidence.update(
            assessment_date=evidence["forecast_origin"],
            q10_calibrated=evidence["q10"],
            q90_calibrated=evidence["q90"],
            rate_unit=self.rate_unit,
            model_sha256=self.model_sha256,
            calibration_sha256=self.calibration_checksum,
            observation_source=self.observation_source,
            raw_endpoints_available=self.raw_endpoints_available,
        )
        return evidence


class PublishedForecastAdapter:
    """Read an explicitly requested point-in-time research publication."""

    def __init__(self, projection: ForecastProjection):
        self._projection = projection

    @classmethod
    def from_environment(cls):
        return cls(ForecastProjection.from_environment())

    def select(self, *, scenario, origin, horizon_days, planning_as_of, mode, require_raw=False):
        if mode != "research":
            raise ValueError("Published research forecasts cannot serve operational requests.")
        if require_raw:
            raise ValueError("Raw quantile endpoints are unavailable.")
        if not _aware(planning_as_of):
            raise ValueError("An offset-aware planning timestamp is required.")
        if planning_as_of > datetime.now(timezone.utc):
            raise ValueError("Future planning timestamps are unavailable.")
        if type(origin) is not date or origin != planning_as_of.astimezone(LOCAL_ZONE).date():
            raise ValueError("Forecast origin is stale or future for the planning timestamp.")
        row = self._projection.select(
            scenario=scenario, origin=origin, horizon_days=horizon_days,
            planning_as_of=planning_as_of, mode=mode, require_raw=require_raw,
        )
        try:
            if row["raw_endpoints_available"] is not False:
                raise ValueError("Publication raw endpoint status is inconsistent.")
            forecast = PublishedForecast(**{field.name: row[field.name] for field in fields(PublishedForecast)})
        except KeyError as exc:
            raise ValueError("Projection returned incomplete publication evidence.") from exc
        if (
            (forecast.scenario, forecast.forecast_origin, forecast.horizon_days)
            != (scenario, origin, horizon_days)
            or forecast.available_at > planning_as_of
        ):
            raise ValueError("Projection returned an inconsistent or unavailable publication.")
        return forecast

    def select_pair(self, *, scenario, origin, planning_as_of, mode, require_raw=False):
        forecasts = tuple(
            self.select(
                scenario=scenario, origin=origin, horizon_days=horizon,
                planning_as_of=planning_as_of, mode=mode, require_raw=require_raw,
            )
            for horizon in (30, 60)
        )
        common = (
            "manifest_sha256", "publication_run_id", "available_at", "availability_basis",
            "input_snapshot_checksum", "model_checksum", "calibration_checksum",
            "observation_cutoff", "origin_port", "destination_port", "execution_kind",
            "generated_at_utc", "data_provider_version",
        )
        if any(getattr(forecasts[0], name) != getattr(forecasts[1], name) for name in common):
            raise ValueError("The two horizons must come from the same verified publication.")
        return forecasts
