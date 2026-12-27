"""Describe authenticated research artifacts; never score, generate or synchronize."""

from datetime import date, datetime, timedelta, timezone
from statistics import mean

from backend.app.database.freight_repository import FreightDataError
from backend.app.database.research_repository import ResearchRepository, ResearchUnavailable
from backend.app.schemas.research import (
    ResearchCoverage, ResearchForecast, ResearchObservation, ResearchOverview,
    ResearchPipeline, ResearchQuery, ResearchScenario, ResearchTrend,
)
from .research_selection import KEY, ZONE, eligible_forecasts


WARNING = "Synthetic Research Data — Not Approved for Operational Use"


class ResearchService:
    def __init__(self, repository=None):
        self.repository = repository or ResearchRepository()

    def overview(self, query: ResearchQuery):
        now = datetime.now(timezone.utc)
        cutoff = query.decision_cutoff or now
        request = query.model_dump(mode="json") | {"decision_cutoff": cutoff.isoformat()}
        try:
            raw = self.repository.load(request)
        except ResearchUnavailable as error:
            return ResearchOverview(read_at_utc=now, decision_cutoff=cutoff,
                integrity="failed" if error.code in {"RESEARCH_INTEGRITY_UNAVAILABLE", "RESEARCH_READER_VERSION_MISMATCH"} else "unavailable",
                warnings=[WARNING, error.code, "No research values or substitute source were served. Configure the existing authenticated workspace and reader environment."])

        registry = {}
        for row in raw["observations"]:
            key = tuple(row[field] for field in KEY)
            registry[key] = ResearchScenario(**row)
        scenarios = [registry[key] for key in sorted(registry)]
        filters = {key: getattr(query, key) for key in KEY}
        selected_keys = {key for key in registry if all(value is None or key[index] == value for index, value in enumerate(filters.values()))}
        if registry and not selected_keys:
            raise FreightDataError("UNSUPPORTED_SCENARIO", "No supported research route, vessel class and commodity combination matches these filters.", 422)
        # Date is not availability: both the completed date and its conservative
        # finalized-run publication bound must precede the selected decision.
        eligible = [ResearchObservation(**row) for row in raw["observations"]
                    if date.fromisoformat(row["assessment_date"]) < cutoff.astimezone(ZONE).date()
                    and datetime.fromisoformat(row["available_at"]) <= cutoff]
        selected = [row for row in eligible if tuple(getattr(row, key) for key in KEY) in selected_keys
                    and (not query.start_date or row.assessment_date >= query.start_date)
                    and (not query.end_date or row.assessment_date <= query.end_date)]
        latest = max((row.assessment_date for row in selected), default=None)
        latest_rows = [row for row in selected if row.assessment_date == latest]
        days = {}
        for row in selected:
            days.setdefault(row.assessment_date, []).append(float(row.rate))
        trend = [ResearchTrend(date=day, average_rate=mean(days[day]), observation_count=len(days[day])) for day in sorted(days)[-90:]]
        forecasts = eligible_forecasts(raw["forecasts"], cutoff, origin=query.origin, horizon=query.horizon_days, filters=filters)
        if query.origin and not forecasts:
            raise FreightDataError("PUBLICATION_INELIGIBLE", "No complete on-time publication was available for this origin at the selected decision cutoff. Late catch-up publications are not eligible.", 422)
        verified = set(raw["projection_verified_ids"])
        projection_ok = bool(forecasts) and all(row["forecast_id"] in verified for row in forecasts)
        forecast_rows = [ResearchForecast(**row, projection_verified=True) for row in forecasts] if projection_ok else []
        health = raw["health"]
        # Health is measured now, not reconstructed historical telemetry. Do not
        # return later publication/synchronization dates for an earlier cutoff.
        def instant(value):
            return value if value and datetime.fromisoformat(value) <= cutoff else None

        def day(value):
            return value if value and date.fromisoformat(value) <= cutoff.astimezone(ZONE).date() else None

        available_publications = [row for row in raw["forecasts"] if datetime.fromisoformat(row["available_at"]) <= cutoff and date.fromisoformat(row["forecast_origin"]) <= cutoff.astimezone(ZONE).date()]
        last_publication = max(available_publications, key=lambda row: row["forecast_origin"], default=None)
        latest_origin = last_publication["forecast_origin"] if last_publication else None
        synchronized_at = instant(health.get("last_successful_synchronization"))
        pipeline = ResearchPipeline(
            checked_at=health.get("observed_at"), state=health.get("state", "UNAVAILABLE"), database_connectivity=health.get("database_connectivity", "unverified"),
            last_successful_synchronization=synchronized_at,
            latest_synchronized_observation_date=day(health.get("latest_synchronized_observation_date")) if synchronized_at else None,
            latest_archived_forecast_origin=day(health.get("latest_archived_forecast_origin")) if synchronized_at else None,
            latest_publication_origin=latest_origin,
            latest_publication_available_at=last_publication["available_at"] if last_publication else None,
            latest_successful_publication_run=instant(raw.get("latest_successful_publication_run")),
            missed_publication_days=max(0, (cutoff.astimezone(ZONE).date() - date.fromisoformat(latest_origin)).days) if latest_origin else None,
            missing_observation_count=health.get("missing_observation_count"), missing_forecast_count=health.get("missing_forecast_count"),
            schedulers=raw["schedulers"],
        )
        stale = latest is None or (cutoff.astimezone(ZONE).date() - latest).days > 1
        warnings = [WARNING, "Observations: authenticated filesystem ledger. Forecasts: authenticated publication plus read-only database projection cross-check.",
                    "Observation availability uses conservative finalized-run completion; the seed has no exact original publication timestamp.",
                    "Pipeline health is measured at read time; it is not reconstructed historical scheduler telemetry.", *raw["warnings"]]
        if stale:
            warnings.append("Research observations are stale or unavailable for the selected decision cutoff; they are not real-time market prices.")
        if forecast_rows and not forecast_rows[0].current_planning_eligible:
            warnings.append("The displayed forecast is an archived research publication, eligible on its own origin day. It is not eligible for current-day planning.")
        if any(scheduler.status != "running" for scheduler in pipeline.schedulers):
            warnings.append("A research scheduler is stopped or unverified. No restart, catch-up or synchronization was triggered.")
        return ResearchOverview(
            read_at_utc=datetime.now(timezone.utc), decision_cutoff=cutoff, status="ready" if selected else "empty", integrity="verified",
            revision=raw["revision"], manifest_sha256=raw["manifest_sha256"], stale=stale,
            latest_observation_date=latest, latest_freight_rate=mean(float(row.rate) for row in latest_rows) if latest_rows else None,
            coverage=ResearchCoverage(start=min((row.assessment_date for row in eligible), default=None), end=max((row.assessment_date for row in eligible), default=None),
                observation_count=len(eligible), selected_observation_count=len(selected), supported_series_count=len(scenarios), route_count=len({row.route_id for row in scenarios})),
            scenarios=scenarios, selected_scenarios=[registry[key] for key in sorted(selected_keys)], observations=latest_rows,
            trend=trend, forecasts=forecast_rows, forecast_status=("current_eligible" if forecast_rows[0].current_planning_eligible else "archived") if forecast_rows else "unavailable",
            pipeline=pipeline, warnings=warnings,
        )
