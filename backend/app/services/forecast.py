"""Read-only on-demand historical LightGBM inference using verified Sprint 2 artifacts."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import BoundedSemaphore, Lock

import numpy as np
import pandas as pd

from backend.app.database.freight_repository import FreightDataError, FreightRepository
from backend.app.schemas.forecast import (
    EvaluationMetric,
    ForecastOverviewResponse,
    ForecastProvenance,
    ForecastQuery,
    ScenarioForecast,
)

KEY = ["route_id", "vessel_class", "commodity"]
ROOT = Path(__file__).resolve().parents[3]
EVALUATION_METRICS_PATH = ROOT / "FreightForcasting" / "data" / "processed" / "capesize_evaluation" / "interval_calibration_metrics.csv"
LOOKBACK_DAYS = 30

_model_lock = Lock()
_cached_engine = None
_inference_gate = BoundedSemaphore(2)


def get_inference_engine():
    """Lazily initialize and reuse the verified frozen Capesize inference engine."""
    global _cached_engine
    with _model_lock:
        if _cached_engine is None:
            try:
                from FreightForcasting.simulated_live.inference import DateIndependentInference
            except (ImportError, ModuleNotFoundError) as error:
                raise FreightDataError(
                    "FORECAST_RUNTIME_UNAVAILABLE",
                    "Forecasting runtime dependencies are unavailable. No fallback model was used.",
                    503,
                ) from error
            try:
                _cached_engine = DateIndependentInference()
            except (OSError, ValueError, TypeError, KeyError) as error:
                raise FreightDataError(
                    "MODEL_INTEGRITY_FAILED",
                    "Frozen forecasting model or calibration failed integrity verification. No unverified artifact was loaded.",
                    503,
                ) from error
        return _cached_engine


def load_evaluation_metric(horizon: int, vessel_class: str | None) -> EvaluationMetric:
    """Read validated 2025 retrospective metrics without extrapolating pooled scope."""
    if not EVALUATION_METRICS_PATH.is_file():
        return EvaluationMetric(
            status="unavailable",
            horizon_days=horizon,
            scope_note="Validated evaluation metrics artifact is unavailable.",
        )
    try:
        frame = pd.read_csv(EVALUATION_METRICS_PATH)
        segment = "vessel_class" if vessel_class else "all"
        value = vessel_class if vessel_class else "all"
        matched = frame[
            frame["period"].eq("2025_previously_inspected_test")
            & frame["model"].eq("vessel_horizon")
            & frame["segment"].eq(segment)
            & frame["value"].eq(value)
            & frame["horizon"].eq(horizon)
        ]
        if len(matched) != 1:
            return EvaluationMetric(
                status="unavailable",
                horizon_days=horizon,
                scope_note="No matching validated evaluation row exists for this horizon and segment.",
            )
        row = matched.iloc[0]
        scope = (
            f"2025 retrospective synthetic holdout across all {value} scenarios ({int(row['n'])} rows); not route-specific."
            if vessel_class
            else f"2025 retrospective synthetic holdout pooled across all 12 scenarios ({int(row['n'])} rows); not scenario-specific."
        )
        return EvaluationMetric(
            status="verified",
            period=str(row["period"]),
            calibration_method=str(row["model"]),
            segment=segment,
            segment_value=value,
            horizon_days=horizon,
            sample_count=int(row["n"]),
            q50_mape_pct=float(row["q50_mape_pct"]),
            empirical_coverage_pct=float(row["coverage_pct"]),
            interval_width_usd_dmt=float(row["interval_width"]),
            mape_definition="Mean absolute percentage error of Q50 median against synthetic 2025 test observations.",
            scope_note=scope,
        )
    except Exception:
        return EvaluationMetric(
            status="unavailable",
            horizon_days=horizon,
            scope_note="Evaluation metrics artifact could not be validated.",
        )


class ForecastService:
    def __init__(self, repository: FreightRepository | None = None, engine_factory=None):
        self.repository = repository or FreightRepository()
        self.engine_factory = engine_factory or get_inference_engine

    def forecasts(self, query: ForecastQuery) -> ForecastOverviewResponse:
        snapshot = self.repository.load(query.source)
        frame = snapshot.frame
        if not {"bdi_proxy_value", "bpi_proxy_value"} <= set(frame.columns):
            raise FreightDataError(
                "FORECAST_INPUTS_UNAVAILABLE",
                "Historical BDI/BPI proxy inputs are unavailable in the loaded snapshot.",
                502,
            )

        # Validate requested scenario filters against the full registry before
        # preserving full 12-scenario context for feature engineering.
        scenarios = frame[KEY].drop_duplicates()
        for field in KEY:
            value = getattr(query, field)
            if value is not None:
                scenarios = scenarios.loc[scenarios[field].eq(value)]
        if scenarios.empty:
            raise FreightDataError(
                "UNSUPPORTED_SCENARIO",
                "No supported route, vessel class and commodity combination matches these filters.",
                422,
            )

        earliest_obs = frame.assessment_date.min().date()
        latest_obs = frame.assessment_date.max().date()
        min_origin = earliest_obs + timedelta(days=LOOKBACK_DAYS)
        max_origin = latest_obs + timedelta(days=1)
        origin = query.origin or max_origin
        if origin < min_origin:
            raise FreightDataError(
                "INSUFFICIENT_LOOKBACK",
                f"Forecast origin {origin.isoformat()} lacks the required 30-day contiguous lookback (earliest valid origin: {min_origin.isoformat()}).",
                422,
            )
        if origin > max_origin:
            raise FreightDataError(
                "INVALID_FORECAST_ORIGIN",
                f"Forecast origin {origin.isoformat()} exceeds the latest valid origin {max_origin.isoformat()} for observations through {latest_obs.isoformat()}.",
                422,
            )

        cutoff = origin - timedelta(days=1)
        window_start = origin - timedelta(days=LOOKBACK_DAYS)
        # Strictly exclude observations after cutoff to prevent target leakage.
        bounded = frame.loc[frame.assessment_date.dt.date.between(window_start, cutoff)].copy()

        engine = self.engine_factory()
        classification = (
            "historical_benchmark"
            if query.source == "postgresql"
            else "historical_csv_benchmark"
        )
        # HistoricalCSVProvider-backed exact replay requires historical_benchmark
        # classification; DateIndependentInference validates exact benchmark rows.
        from FreightForcasting.simulated_live.forecast_contract import DataSource

        acquired = _inference_gate.acquire(timeout=30)
        if not acquired:
            raise FreightDataError(
                "FORECAST_BUSY",
                "Forecast inference capacity is currently busy. Retry shortly.",
                503,
            )
        try:
            raw_forecasts = engine.forecast(
                bounded,
                origin=origin.isoformat(),
                cutoff=cutoff.isoformat(),
                data_source_classification=DataSource.HISTORICAL.value,
                data_provider_version=f"dashboard1-{query.source}-v1",
            )
        except ValueError as error:
            raise FreightDataError(
                "FORECAST_INPUT_INVALID",
                "Historical observations failed point-in-time forecast window validation.",
                422,
            ) from error
        except FreightDataError:
            raise
        except Exception as error:
            raise FreightDataError(
                "FORECAST_INFERENCE_FAILED",
                "Forecast inference failed during execution. No fallback predictions were served.",
                503,
            ) from error
        finally:
            _inference_gate.release()

        selected = raw_forecasts.loc[raw_forecasts["horizon_days"].eq(query.horizon_days)].copy()
        for field in KEY:
            if (value := getattr(query, field)) is not None:
                selected = selected.loc[selected[field].eq(value)]

        items: list[ScenarioForecast] = []
        for row in selected.sort_values(KEY).itertuples(index=False):
            q10, q50, q90 = float(row.q10), float(row.q50), float(row.q90)
            if not (np.isfinite([q10, q50, q90]).all() and 0 < q10 <= q50 <= q90):
                raise FreightDataError(
                    "FORECAST_OUTPUT_INVALID",
                    "Generated forecast quantiles failed finite ordering validation.",
                    502,
                )
            items.append(
                ScenarioForecast(
                    forecast_id=str(row.forecast_id),
                    route_id=str(row.route_id),
                    origin_port=str(row.origin_port),
                    destination_port=str(row.destination_port),
                    vessel_class=str(row.vessel_class),
                    commodity=str(row.commodity),
                    horizon_days=int(row.horizon_days),
                    forecast_origin=date.fromisoformat(str(row.forecast_origin)),
                    observation_cutoff=date.fromisoformat(str(row.observation_cutoff)),
                    target_date=date.fromisoformat(str(row.target_date)),
                    q10=q10,
                    q50=q50,
                    q90=q90,
                    raw_quantile_crossing=bool(row.raw_quantile_crossing),
                )
            )

        age = max(0, (datetime.now(timezone.utc).date() - latest_obs).days)
        warnings = [
            "Retrospective synthetic model output generated on demand from historical benchmark observations — not a live or approved operational forecast.",
            "Evaluation metrics reflect 2025 synthetic holdout performance and do not establish real-world commercial accuracy.",
        ]
        if query.source == "research_csv":
            warnings.append("Explicit validated CSV fallback used for inference inputs; PostgreSQL contents are not established.")
        if age > 30:
            warnings.append(f"Historical observations end {latest_obs.isoformat()} ({age} days old); forecast origin {origin.isoformat()} is retrospective.")

        first_row = raw_forecasts.iloc[0]
        provenance = ForecastProvenance(
            source=query.source,
            read_at_utc=snapshot.read_at,
            model_version=str(first_row["model_version"]),
            model_checksum=str(first_row["model_checksum"]),
            calibration_checksum=str(first_row["calibration_checksum"]),
            input_snapshot_checksum=str(first_row["input_snapshot_checksum"]),
            stale=age > 30,
            historical_age_days=age,
            warnings=warnings,
        )
        target_date = origin + timedelta(days=query.horizon_days)
        return ForecastOverviewResponse(
            provenance=provenance,
            filters=query,
            forecast_origin=origin,
            observation_cutoff=cutoff,
            target_date=target_date,
            forecasts=items,
            evaluation=load_evaluation_metric(query.horizon_days, query.vessel_class),
            status="ready" if items else "empty",
        )
