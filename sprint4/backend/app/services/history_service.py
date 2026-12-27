"""Bounded historical observation reads through the existing Sprint 1 loaders."""

from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
import sys

import pandas as pd

from app.schemas.history import HistoricalObservationQuery, HistoricalObservationsResponse

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

SUPPORTED_SCENARIOS = {
    ("AUS-HYD-PRD", "Capesize", "coking_coal"),
    ("AUS-HYD-PRD", "Capesize", "thermal_coal"),
    ("AUS-HYD-VIZ", "Capesize", "coking_coal"),
    ("AUS-HYD-VIZ", "Capesize", "thermal_coal"),
    ("AUS-HYD-HLD", "Handymax", "thermal_coal"),
    ("AUS-HYD-HLD", "Supramax", "thermal_coal"),
    ("AUS-HYD-PRD", "Panamax", "coking_coal"),
    ("AUS-HYD-PRD", "Panamax", "thermal_coal"),
    ("AUS-HYD-PRD", "Supramax", "thermal_coal"),
    ("AUS-HYD-VIZ", "Panamax", "coking_coal"),
    ("AUS-HYD-VIZ", "Panamax", "thermal_coal"),
    ("AUS-HYD-VIZ", "Supramax", "thermal_coal"),
}
MAX_RANGE_DAYS = 1825
MAX_OBSERVATIONS = 2000


class HistoricalDataError(RuntimeError):
    def __init__(self, code: str, message: str, status_code: int) -> None:
        self.code = code
        self.status_code = status_code
        super().__init__(message)


class HistoricalDataUnavailable(HistoricalDataError):
    def __init__(self, source: str) -> None:
        super().__init__(
            "historical_source_unavailable",
            f"The explicitly selected {source} historical source is unavailable. Select another source to retry; no fallback was used.",
            503,
        )


def _load_csv() -> pd.DataFrame:
    from FreightForcasting.freight_data import load_research_observations

    return load_research_observations()


def _load_database() -> pd.DataFrame:
    from FreightForcasting.freight_data import load_freight_observations

    # The existing loader enforces SET TRANSACTION READ ONLY and validates sources,
    # full daily coverage, scenario keys, classifications, and units.
    return load_freight_observations(require_capesize=True)


@lru_cache(maxsize=1)
def _cached_csv() -> pd.DataFrame:
    return _load_csv()


class HistoricalDataService:
    def query(self, request: HistoricalObservationQuery) -> HistoricalObservationsResponse:
        scenario = (request.route_id, request.vessel_class, request.commodity)
        if scenario not in SUPPORTED_SCENARIOS:
            raise HistoricalDataError("unsupported_scenario", "Choose one of the verified historical scenarios.", 422)
        if request.start_date > request.end_date:
            raise HistoricalDataError("invalid_date_range", "The start date must be on or before the end date.", 422)
        if (request.end_date - request.start_date).days > MAX_RANGE_DAYS:
            raise HistoricalDataError("date_range_too_large", "Choose a date range of five years or less.", 422)

        try:
            frame = _cached_csv() if request.source == "research_csv" else _load_database()
        except Exception:
            raise HistoricalDataUnavailable(request.source) from None

        selected = frame.loc[
            frame["route_id"].eq(request.route_id)
            & frame["vessel_class"].eq(request.vessel_class)
            & frame["commodity"].eq(request.commodity)
        ].copy()
        if selected.empty:
            raise HistoricalDataError("history_unavailable", "No historical observations are available for this scenario.", 404)

        selected["assessment_date"] = pd.to_datetime(selected["assessment_date"], errors="raise").dt.date
        available_start = min(selected["assessment_date"])
        available_end = max(selected["assessment_date"])
        if request.start_date < available_start or request.end_date > available_end:
            raise HistoricalDataError(
                "date_out_of_range",
                f"Choose dates within the available range {available_start.isoformat()} through {available_end.isoformat()}.",
                422,
            )
        selected = selected.loc[
            selected["assessment_date"].between(request.start_date, request.end_date)
        ].sort_values("assessment_date", kind="stable")
        if len(selected) > MAX_OBSERVATIONS:
            raise HistoricalDataError("response_too_large", "The selected historical range exceeds the response limit.", 422)
        if selected["assessment_date"].duplicated().any():
            raise HistoricalDataError("invalid_source_data", "The selected source contains duplicate scenario dates.", 503)

        points = []
        for row in selected.itertuples(index=False):
            points.append({
                "assessment_date": row.assessment_date,
                "freight_rate": float(row.freight_rate_usd_per_tonne),
                # Database source_id/lane_id are storage-local surrogate keys.
                # source_reference is stable across the validated CSV and DB copy.
                "source_identity": str(row.source_reference),
                "data_classification": str(row.target_data_type),
            })
        if not points:
            raise HistoricalDataError("history_unavailable", "No observations fall within the requested date range.", 404)

        identities = sorted({point["source_identity"] for point in points})
        classifications = sorted({point["data_classification"] for point in points})
        index_classifications = sorted(set(selected["index_data_type"].astype(str)))
        if len(classifications) != 1 or len(index_classifications) != 1:
            raise HistoricalDataError("invalid_source_data", "The selected source has inconsistent data classifications.", 503)
        return HistoricalObservationsResponse(
            route_id=request.route_id,
            vessel_class=request.vessel_class,
            commodity=request.commodity,
            requested_start_date=request.start_date,
            requested_end_date=request.end_date,
            available_start_date=available_start,
            available_end_date=available_end,
            observation_count=len(points),
            observations=points,
            assessment_date=max(point["assessment_date"] for point in points),
            source=request.source,
            source_identity=identities,
            data_classification=classifications[0],
            index_classification=index_classifications[0],
            latest_available_observation_date=available_end,
            assessed_at=datetime.now(timezone.utc),
        )


_service = HistoricalDataService()


def get_historical_data_service() -> HistoricalDataService:
    return _service
