"""Historical descriptive statistics only. No model imports or inference."""

import hashlib

from datetime import date, datetime, timezone

from backend.app.database.freight_repository import FreightDataError, FreightRepository, FreightSnapshot
from backend.app.schemas.overview import (
    Cohort, FilterOptionsResponse, HistoricalKpis, OverviewQuery, OverviewResponse,
    Provenance, Scenario, TrendPoint, TrendsResponse,
)

KEY = ["route_id", "vessel_class", "commodity"]
RATE = "freight_rate_usd_per_tonne"


class OverviewService:
    def __init__(self, repository: FreightRepository | None = None):
        self.repository = repository or FreightRepository()

    def _prepare(self, query: OverviewQuery):
        snapshot = self.repository.load(query.source)
        frame = snapshot.frame
        scenarios = frame[KEY].drop_duplicates()
        for field in KEY:
            value = getattr(query, field)
            if value is not None:
                scenarios = scenarios.loc[scenarios[field].eq(value)]
        if scenarios.empty:
            raise FreightDataError(
                "UNSUPPORTED_SCENARIO",
                "No supported route, vessel class and commodity combination matches these filters. Use the scenario registry from /overview/filters.",
                422,
            )
        selected = frame
        for field in KEY:
            if (value := getattr(query, field)) is not None:
                selected = selected.loc[selected[field].eq(value)]
        if query.start_date:
            selected = selected.loc[selected.assessment_date.dt.date >= query.start_date]
        if query.end_date:
            selected = selected.loc[selected.assessment_date.dt.date <= query.end_date]
        return snapshot, selected

    @staticmethod
    def _scenarios(frame):
        fields = ["route_id", "origin_port", "destination_port", "vessel_class", "commodity"]
        return [Scenario(**row) for row in frame[fields].drop_duplicates().sort_values(KEY).to_dict("records")]

    @staticmethod
    def provenance(snapshot: FreightSnapshot) -> Provenance:
        frame = snapshot.frame
        start, end = frame.assessment_date.min().date(), frame.assessment_date.max().date()
        age = max(0, (datetime.now(timezone.utc).date() - end).days)
        series = len(frame[KEY].drop_duplicates())
        matches = len(frame) == 21912 and series == 12 and start == date(2021, 1, 1) and end == date(2025, 12, 31)
        warnings = ["Synthetic historical benchmark; not observed freight market data or operational approval."]
        if snapshot.source == "research_csv":
            warnings.append("Explicit validated CSV fallback. PostgreSQL contents and availability are not established by this response.")
        if age > 30:
            warnings.append(f"Historical archive ends {end.isoformat()} ({age} days old); not a live market feed.")
        if not matches:
            warnings.append("Observed snapshot differs from the documented 21,912-row / 12-series / 2021–2025 benchmark.")
        return Provenance(
            source=snapshot.source, read_at_utc=snapshot.read_at, dataset_revision=snapshot.revision,
            dataset_observation_count=len(frame), dataset_series_count=series,
            coverage_start=start, coverage_end=end, benchmark_matches_documented=matches,
            historical_age_days=age, stale=age > 30, warnings=warnings,
        )

    def overview(self, query: OverviewQuery) -> OverviewResponse:
        snapshot, selected = self._prepare(query)
        return OverviewResponse(
            filters=query, provenance=self.provenance(snapshot),
            kpis=HistoricalKpis(
                average_freight_rate=float(selected[RATE].mean()) if len(selected) else None,
                historical_observation_count=len(selected),
                distinct_route_count=int(selected.route_id.nunique()),
                supported_series_count=len(selected[KEY].drop_duplicates()),
                vessel_classes=sorted(selected.vessel_class.unique().tolist()),
                commodities=sorted(selected.commodity.unique().tolist()),
                earliest_observation_date=selected.assessment_date.min().date() if len(selected) else None,
                latest_observation_date=selected.assessment_date.max().date() if len(selected) else None,
            ),
            selected_scenarios=self._scenarios(selected), status="ready" if len(selected) else "empty",
        )

    def filters(self, query: OverviewQuery) -> FilterOptionsResponse:
        snapshot, _ = self._prepare(query)
        # The complete validated registry remains available even for empty date windows.
        frame = snapshot.frame
        return FilterOptionsResponse(
            provenance=self.provenance(snapshot), scenarios=self._scenarios(frame),
            routes=frame[["route_id", "origin_port", "destination_port"]].drop_duplicates().sort_values("route_id").to_dict("records"),
            vessel_classes=sorted(frame.vessel_class.unique().tolist()),
            commodities=sorted(frame.commodity.unique().tolist()),
        )

    def trends(self, query: OverviewQuery) -> TrendsResponse:
        snapshot, selected = self._prepare(query)
        selected = selected.copy()
        frequency = {"day": "D", "week": "W-SUN", "month": "M"}[query.granularity]
        selected["bucket"] = selected.assessment_date.dt.to_period(frequency).dt.start_time
        buckets = selected.groupby("bucket", sort=True)
        summary = buckets[RATE].agg(["mean", "size"])
        # Source proxies repeat across scenarios. Reject conflicting values on the
        # same date rather than silently picking an arbitrary row, then give each
        # observed day one vote.
        for field in ("bdi", "bpi"):
            column = f"{field}_proxy_value"
            if column in selected:
                conflicts = selected.groupby("assessment_date")[column].nunique(dropna=False)
                if (conflicts > 1).any():
                    raise FreightDataError(
                        "DATA_VALIDATION_FAILED",
                        f"Conflicting {field.upper()} proxy values found for the same observation date.",
                        502,
                    )
        daily = selected.drop_duplicates("assessment_date").groupby("bucket")
        for field in ("bdi", "bpi"):
            column = f"{field}_proxy_value"
            summary[field] = daily[column].mean() if column in selected else None
        points = [TrendPoint(date=row.Index.date(), average_freight_rate=row.mean,
                             observation_count=row.size, bdi_proxy=row.bdi, bpi_proxy=row.bpi)
                  for row in summary.itertuples()]
        cohorts = []
        if "cargo_tonnes" not in selected:
            selected["cargo_tonnes"] = None
        for _, group in selected.groupby([*KEY, "cargo_tonnes"], dropna=False, sort=True):
            row = group.iloc[0]
            dates = group.assessment_date.sort_values()
            cohorts.append(Cohort(
                **{key: row[key] for key in [*KEY, "origin_port", "destination_port"]},
                cargo_tonnes=row.cargo_tonnes, start=dates.min().date(), end=dates.max().date(),
                dates_key=hashlib.sha256(dates.to_numpy(dtype="datetime64[D]").astype("<i8").tobytes()).hexdigest(),
                observation_count=len(group), average_rate=group[RATE].mean(),
                minimum=group[RATE].min(), maximum=group[RATE].max(),
            ))
        return TrendsResponse(provenance=self.provenance(snapshot), filters=query, points=points,
                              cohorts=cohorts, status="ready" if points else "empty")
