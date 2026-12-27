"""Point-in-time selection of already authenticated research publications."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Kolkata")
KEY = ("route_id", "vessel_class", "commodity")


def eligible_forecasts(rows, cutoff, *, origin=None, horizon=30, filters=None):
    filters = filters or {}
    eligible = []
    for row in rows:
        published = datetime.fromisoformat(str(row["available_at"]))
        day = date.fromisoformat(str(row["forecast_origin"]))
        # A late catch-up cannot become eligible merely by moving the clock.
        if published > cutoff or day > cutoff.astimezone(ZONE).date() or published.astimezone(ZONE).date() > day:
            continue
        if origin is not None and day != origin:
            continue
        eligible.append(row)
    if not eligible:
        return []
    latest = max(str(row["forecast_origin"]) for row in eligible)
    selected = []
    for row in eligible:
        if str(row["forecast_origin"]) != latest or row["horizon_days"] != horizon:
            continue
        if any(value is not None and row[key] != value for key, value in filters.items()):
            continue
        day = date.fromisoformat(latest)
        bound = min(cutoff, datetime.combine(day + timedelta(days=1), time.min, ZONE) - timedelta(microseconds=1))
        if datetime.fromisoformat(str(row["available_at"])) > bound:
            continue
        selected.append(row | {"eligibility_cutoff": bound.isoformat(), "current_planning_eligible": day == cutoff.astimezone(ZONE).date()})
    return selected
