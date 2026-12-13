"""Pinned inputs and filesystem boundaries for rolling research."""

from datetime import date, datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from FreightForcasting.simulated_live.csv_provider import FROZEN_V2_PATH, FROZEN_V2_SHA
from FreightForcasting.simulated_live.generate_extension import CHECKPOINT_NAME, CSV_NAME, MANIFEST_NAME
from FreightForcasting.simulated_live.provider import DEFAULT_OUTPUT, HERE, ROOT


WORKSPACE = DEFAULT_OUTPUT / "rolling_research_v2"
FROZEN = FROZEN_V2_PATH.parent
FROZEN_END = date(2026, 12, 5)
V2_SPEC = HERE / "specs" / "v2"
V2_CONFIG = V2_SPEC / "simulation_config.json"
V2_BOUNDARY = V2_SPEC / "boundary_manifest.json"
GENERATOR_VERSION = "freightiq-sim-v2"
PROVIDER_VERSION = "rolling-research-v2-v1"
LOCAL_ZONE = ZoneInfo("Asia/Kolkata")
SCHEDULE_TIME = time(0, 15)
MISFIRE_GRACE_SECONDS = 3600
FROZEN_HASHES = {
    CSV_NAME: FROZEN_V2_SHA,
    CHECKPOINT_NAME: "3e6ff5c489de0a34eb14b5b6371276d4a25de73069d6b7dc391ef045f039b928",
    MANIFEST_NAME: "4c2979213b83e119981b78794ed9e0a4b3802ece0229403ddce47156ef9ea18a",
}
SPEC_HASHES = {
    V2_CONFIG: "8a112610c955ed991e9e52691ab31ab7951f467bc54da4d4e9e3e285798baf75",
    V2_BOUNDARY: "0f82e61bdd3045718b736a4b495508650878b2b4c5db971a94203d4e2a3c5e28",
}


def checked_workspace(path, *, simulated=False):
    workspace = Path(path).resolve()
    if workspace == WORKSPACE and not simulated:
        return workspace
    if workspace.is_relative_to(ROOT) or ROOT.is_relative_to(workspace):
        raise ValueError("Use the default research ledger or a dedicated workspace outside the repository. "
                         "Explicit-date runs require an isolated workspace outside the repository.")
    return workspace


def scheduled_time(origin):
    return datetime.combine(origin, SCHEDULE_TIME, LOCAL_ZONE)


def utc_now():
    return datetime.now(timezone.utc)
