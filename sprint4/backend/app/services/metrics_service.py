"""Read-only historical evaluation metrics from the frozen Sprint 3 artifact."""

import csv
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.schemas.metrics import ForecastHorizonMetrics, ForecastMetricsResponse


REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
METRICS_PATH = REPOSITORY_ROOT / "FreightForcasting/data/processed/capesize_h1_h60/models/test_metrics.csv"
MODEL = "two_horizon_frozen"


class MetricsUnavailable(RuntimeError):
    """Verified evaluation metrics could not be read safely."""


class ForecastMetricsService:
    def __init__(self, path: Path = METRICS_PATH) -> None:
        self.path = path

    @lru_cache(maxsize=1)
    def _rows(self) -> tuple[dict[str, str], ...]:
        try:
            with self.path.open(newline="", encoding="utf-8") as source:
                rows = tuple(csv.DictReader(source))
        except (OSError, UnicodeError, csv.Error):
            raise MetricsUnavailable("Frozen historical evaluation metrics are unavailable.") from None
        if not rows or not {"Model", "Segment", "Horizon", "Rows"}.issubset(rows[0]):
            raise MetricsUnavailable("Frozen historical evaluation metrics are unavailable.")
        return rows

    def get(self, segment: Literal["all", "capesize", "non_capesize"]) -> ForecastMetricsResponse:
        source_segment = {"all": "all", "capesize": "capesize", "non_capesize": "original"}[segment]
        selected = [row for row in self._rows() if row.get("Model") == MODEL and row.get("Segment") == source_segment]
        metrics: list[ForecastHorizonMetrics] = []
        try:
            for row in selected:
                horizon = int(row["Horizon"])
                if horizon not in (30, 60):
                    continue
                metrics.append(ForecastHorizonMetrics(
                    horizon_days=horizon,
                    rows=int(row["Rows"]),
                    q10_pinball=float(row["Q10 Pinball Loss"]),
                    q50_pinball=float(row["Q50 Pinball Loss"]),
                    q90_pinball=float(row["Q90 Pinball Loss"]),
                    q50_mae=float(row["Q50 MAE"]),
                    q50_rmse=float(row["Q50 RMSE"]),
                    q50_mape=float(row["Q50 MAPE (%)"]),
                    interval_coverage=float(row["Q10-Q90 Coverage (%)"]),
                    interval_width=float(row["Average Interval Width"]),
                ))
        except (KeyError, TypeError, ValueError):
            raise MetricsUnavailable("Frozen historical evaluation metrics are unavailable.") from None
        metrics.sort(key=lambda item: item.horizon_days)
        if len(metrics) != 2:
            raise MetricsUnavailable("Frozen historical evaluation metrics are unavailable.")
        return ForecastMetricsResponse(
            model_identifier="two_horizon_frozen",
            model_segment=segment,
            evaluation_split="synthetic 2025 test split",
            evaluation_start_date="2025-01-01",
            evaluation_end_date="2025-12-31",
            source_artifact=self.path.relative_to(REPOSITORY_ROOT).as_posix(),
            data_classification="synthetic",
            rate_unit="USD/DMT",
            metrics=metrics,
        )


@lru_cache(maxsize=1)
def get_metrics_service() -> ForecastMetricsService:
    return ForecastMetricsService()
