"""Foreground APScheduler entry point for research-only reconciliation."""

import argparse
import logging
from pathlib import Path
import signal

from apscheduler.events import EVENT_JOB_MISSED
from apscheduler.schedulers.blocking import BlockingScheduler

from .config import LOCAL_ZONE, MISFIRE_GRACE_SECONDS, SCHEDULE_TIME, WORKSPACE
from .pipeline import run_daily


LOGGER = logging.getLogger(__name__)
JOB_ID = "freightiq-rolling-v2-research"


def reconcile(workspace, trigger):
    try:
        run_daily(workspace, trigger=trigger)
    except Exception as error:
        # Persisted execution records are written by the pipeline when it obtains the lock.
        LOGGER.error("Research %s reconciliation stopped: %s", trigger, error)


def build_scheduler(workspace=WORKSPACE):
    scheduler = BlockingScheduler(timezone=LOCAL_ZONE)
    scheduler.add_job(reconcile, "cron", id=JOB_ID, args=[workspace, "scheduled"],
                      hour=SCHEDULE_TIME.hour, minute=SCHEDULE_TIME.minute, timezone=LOCAL_ZONE,
                      max_instances=1, coalesce=True, misfire_grace_time=MISFIRE_GRACE_SECONDS)
    scheduler.add_listener(lambda event: reconcile(workspace, "misfire"), EVENT_JOB_MISSED)
    return scheduler


def stop_on_signal(signum, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=WORKSPACE)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    scheduler = build_scheduler(args.workspace)
    previous = signal.signal(signal.SIGTERM, stop_on_signal)
    try:
        reconcile(args.workspace, "startup")
        scheduler.start()
    except KeyboardInterrupt:
        pass
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=True)
        signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    main()
