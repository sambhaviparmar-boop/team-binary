"""Persistence boundary for Sprint 4 forecasts; historical observations remain read-only."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import json
import re
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from app.schemas.forecast import ForecastResponse
from app.core.config import get_settings


class ForecastHistoryUnavailable(RuntimeError):
    pass


class IdempotencyConflict(ValueError):
    pass


def _schema_identifier(schema: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", schema):
        raise ValueError("Forecast history schema is invalid.")
    return schema


def _request_hash(forecast: ForecastResponse) -> str:
    request = {
        "route_id": forecast.route_id,
        "vessel_class": forecast.vessel_class,
        "commodity": forecast.commodity,
        "as_of_date": forecast.as_of_date.isoformat(),
        "horizon_days": forecast.horizon_days,
    }
    encoded = json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


class ForecastHistoryRepository:
    def __init__(self, database_url: str, schema: str = "sprint4") -> None:
        if not database_url:
            raise ValueError("A dedicated forecast-history database URL is required.")
        self.database_url = database_url
        self.schema = _schema_identifier(schema)

    def _connect(self):
        return psycopg.connect(
            self.database_url,
            connect_timeout=3,
            options="-c statement_timeout=5000 -c lock_timeout=3000",
        )

    def save(self, forecast: ForecastResponse, idempotency_key: UUID) -> ForecastResponse:
        table = sql.Identifier(self.schema, "forecast_history")
        request_hash = _request_hash(forecast)
        saved = forecast.model_copy(update={
            "idempotency_key": idempotency_key,
            "persistence_status": "saved",
            "persistence_error": None,
        })
        values = saved.model_dump(mode="json")
        try:
            with self._connect() as connection, connection.cursor() as cursor:
                cursor.execute(
                    sql.SQL("""
                        INSERT INTO {} (
                            forecast_id, generated_at, route_id, vessel_class, commodity,
                            forecast_origin, forecast_horizon_days, forecast_target,
                            q10_raw, q50_raw, q90_raw, q10_calibrated, q50, q90_calibrated,
                            rate_unit, model_identity, model_sha256, calibration_identity,
                            calibration_sha256, feature_cutoff_date, data_source,
                            data_classification, idempotency_key, request_hash, response_snapshot
                        ) VALUES (
                            %(forecast_id)s, %(generated_at)s, %(route_id)s, %(vessel_class)s, %(commodity)s,
                            %(forecast_origin)s, %(forecast_horizon_days)s, %(forecast_target)s,
                            %(q10_raw)s, %(q50_raw)s, %(q90_raw)s, %(q10_calibrated)s, %(q50)s, %(q90_calibrated)s,
                            %(rate_unit)s, %(model_identity)s, %(model_sha256)s, %(calibration_identity)s,
                            %(calibration_sha256)s, %(feature_cutoff_date)s, %(data_source)s,
                            %(data_classification)s, %(idempotency_key)s, %(request_hash)s, %(response_snapshot)s
                        )
                        ON CONFLICT (idempotency_key) DO NOTHING
                        RETURNING forecast_id
                    """).format(table), {
                        "forecast_id": UUID(saved.request_id),
                        "generated_at": saved.generated_at,
                        "route_id": saved.route_id,
                        "vessel_class": saved.vessel_class,
                        "commodity": saved.commodity,
                        "forecast_origin": saved.as_of_date,
                        "forecast_horizon_days": saved.horizon_days,
                        "forecast_target": saved.target_date,
                        "q10_raw": saved.q10_raw,
                        "q50_raw": saved.q50_raw,
                        "q90_raw": saved.q90_raw,
                        "q10_calibrated": saved.q10_calibrated,
                        "q50": saved.q50,
                        "q90_calibrated": saved.q90_calibrated,
                        "rate_unit": saved.rate_unit,
                        "model_identity": saved.model_identifier,
                        "model_sha256": saved.model_sha256,
                        "calibration_identity": saved.calibration_provenance,
                        "calibration_sha256": saved.calibration_sha256,
                        "feature_cutoff_date": saved.latest_observation_date,
                        "data_source": saved.observation_source,
                        "data_classification": saved.data_classification,
                        "idempotency_key": idempotency_key,
                        "request_hash": request_hash,
                        "response_snapshot": Jsonb(values),
                    },
                )
                inserted = cursor.fetchone()
                if inserted:
                    return saved
                cursor.execute(
                    sql.SQL("SELECT request_hash, response_snapshot FROM {} WHERE idempotency_key = %s").format(table),
                    (idempotency_key,),
                )
                prior = cursor.fetchone()
                if prior is None:
                    raise ForecastHistoryUnavailable("Forecast history could not confirm the saved record.")
                if prior[0] != request_hash:
                    raise IdempotencyConflict("This idempotency key was already used for a different forecast request.")
                return ForecastResponse.model_validate(prior[1])
        except (IdempotencyConflict, ForecastHistoryUnavailable):
            raise
        except psycopg.Error:
            raise ForecastHistoryUnavailable("Forecast history is temporarily unavailable.") from None
    def get(self, forecast_id: UUID) -> ForecastResponse | None:
        table = sql.Identifier(self.schema, "forecast_history")
        try:
            with self._connect() as connection, connection.cursor() as cursor:
                cursor.execute(sql.SQL("SELECT response_snapshot FROM {} WHERE forecast_id = %s").format(table), (forecast_id,))
                row = cursor.fetchone()
            return ForecastResponse.model_validate(row[0]) if row else None
        except psycopg.Error:
            raise ForecastHistoryUnavailable("Forecast history is temporarily unavailable.") from None
    def list(
        self,
        *,
        limit: int,
        offset: int,
        route_id: str | None = None,
        vessel_class: str | None = None,
        commodity: str | None = None,
        horizon_days: int | None = None,
        origin_date: date | None = None,
        generated_from: date | None = None,
        generated_to: date | None = None,
    ) -> tuple[list[ForecastResponse], int]:
        table = sql.Identifier(self.schema, "forecast_history")
        filters: list[sql.Composable] = []
        parameters: list[Any] = []
        for column, value in (
            ("route_id", route_id), ("vessel_class", vessel_class), ("commodity", commodity),
            ("forecast_horizon_days", horizon_days), ("forecast_origin", origin_date),
        ):
            if value is not None:
                filters.append(sql.SQL("{} = %s").format(sql.Identifier(column)))
                parameters.append(value)
        if generated_from is not None:
            filters.append(sql.SQL("generated_at >= %s"))
            parameters.append(datetime.combine(generated_from, time.min, tzinfo=timezone.utc))
        if generated_to is not None:
            filters.append(sql.SQL("generated_at < %s"))
            parameters.append(datetime.combine(generated_to + timedelta(days=1), time.min, tzinfo=timezone.utc))
        where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(filters) if filters else sql.SQL("")
        try:
            with self._connect() as connection, connection.cursor() as cursor:
                cursor.execute(sql.SQL("SELECT count(*) FROM {}{}").format(table, where), parameters)
                total = cursor.fetchone()[0]
                cursor.execute(
                    sql.SQL("SELECT response_snapshot FROM {}{} ORDER BY generated_at DESC, forecast_id DESC LIMIT %s OFFSET %s").format(table, where),
                    [*parameters, limit, offset],
                )
                items = [ForecastResponse.model_validate(row[0]) for row in cursor.fetchall()]
            return items, total
        except psycopg.Error:
            raise ForecastHistoryUnavailable("Forecast history is temporarily unavailable.") from None


def get_forecast_history_repository() -> ForecastHistoryRepository | None:
    settings = get_settings()
    if not settings.forecast_history_database_url:
        return None
    return ForecastHistoryRepository(settings.forecast_history_database_url, settings.forecast_history_schema)
