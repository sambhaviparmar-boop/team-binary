"""Schedule the research synchronization worker independently of the publisher."""

import argparse
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
import json
import logging
import math
from pathlib import Path
import signal
import subprocess
import sys
from threading import Event, Lock
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg

from apscheduler.jobstores.base import JobLookupError
from apscheduler.schedulers.background import BackgroundScheduler

from ..automation.config import LOCAL_ZONE, SCHEDULE_TIME
from .connection import ResearchTarget
from .forecast_sync import environment_target, verify_archive_role
from .sync_worker import RetryPolicy, run_worker


LOGGER = logging.getLogger(__name__)
DAILY = "research-sync-daily"
STARTUP = "research-sync-startup"
FOLLOWUP = "research-sync-followup"


@dataclass(frozen=True)
class Schedule:
    zone: str = "Asia/Kolkata"
    daily: time = time(0, 30)
    interval_minutes: int = 15
    window_minutes: int = 120
    shutdown_seconds: float = 30
    startup: bool = True
    retry: RetryPolicy = RetryPolicy()

    def __post_init__(self):
        ZoneInfo(self.zone)
        if self.daily.tzinfo or self.daily.second or self.daily.microsecond:
            raise ValueError("Use a local daily time in HH:MM format.")
        if self.interval_minutes <= 0 or not 0 <= self.window_minutes < 1440:
            raise ValueError("Use a positive follow-up interval and a window from 0 to 1439 minutes.")
        if not math.isfinite(self.shutdown_seconds) or not 0 <= self.shutdown_seconds <= 300:
            raise ValueError("Use a shutdown grace period from 0 to 300 seconds.")


def worker_command(workspace, policy):
    return [
        sys.executable, "-B", "-m", "FreightForcasting.simulated_live.database.sync_worker",
        "--once", "--workspace", str(workspace), "--max-retries", str(policy.max_retries),
        "--retry-initial-seconds", str(policy.initial_seconds),
        "--retry-maximum-seconds", str(policy.maximum_seconds),
    ]


class SyncScheduler:
    def __init__(self, workspace, schedule=Schedule(), *, clock=None, command=None):
        self.schedule = schedule
        self.zone = ZoneInfo(schedule.zone)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.command = command if command is not None else worker_command(workspace, schedule.retry)
        self.scheduler = BackgroundScheduler(timezone=self.zone)
        self.guard = Lock()
        self.stopping = False
        self.process = None
        self.scheduler.add_job(
            self.reconcile, "cron", id=DAILY, args=["daily"],
            hour=schedule.daily.hour, minute=schedule.daily.minute,
            max_instances=1, coalesce=True, misfire_grace_time=None,
        )
        if schedule.startup:
            self.scheduler.add_job(
                self.reconcile, "date", id=STARTUP, run_date=self.clock(), args=["startup"],
                misfire_grace_time=None,
            )

    def start(self):
        self.scheduler.start()

    def _eligible_followup(self, report, now):
        issue = report.get("error_classification")
        if issue is not None:
            return issue in {"concurrency", "transient_database"}
        if report.get("outcome") not in {"synchronized", "up_to_date", "pending"}:
            return False
        local = now.astimezone(LOCAL_ZONE)
        expected = local.date() - timedelta(days=int(local.time() < SCHEDULE_TIME))
        finalized = report.get("latest_finalized_forecast_origin") or ""
        return bool(report.get("pending_publication_origins")) or finalized < expected.isoformat()

    def reconcile(self, trigger, deadline=None):
        with self.guard:
            started = self.clock()
            if self.stopping or self.process is not None or (deadline is not None and started > deadline):
                return
            if deadline is None:
                try:
                    self.scheduler.remove_job(FOLLOWUP)
                except JobLookupError:
                    pass
                deadline = started + timedelta(minutes=self.schedule.window_minutes)
            try:
                process = self.process = subprocess.Popen(
                    self.command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    encoding="utf-8", errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                    start_new_session=sys.platform != "win32",
                )
            except OSError:
                LOGGER.error("Research synchronization worker could not be started.")
                return

        report = {"outcome": "worker_interrupted"}
        try:
            output, _ = process.communicate()
            report = json.loads(output)
            if not isinstance(report, dict):
                raise ValueError("Worker result must be an object.")
        except (OSError, ValueError):
            report = {"outcome": "worker_interrupted"}
        finally:
            with self.guard:
                self.process = None
                if not self.stopping:
                    self._finish(trigger, deadline, report)

    def _finish(self, trigger, deadline, report):
        now = self.clock()
        followup_needed = self._eligible_followup(report, now)
        next_run = now + timedelta(minutes=self.schedule.interval_minutes)
        scheduled = followup_needed and next_run <= deadline
        if scheduled:
            self.scheduler.add_job(
                self.reconcile, "date", id=FOLLOWUP, run_date=next_run,
                args=["followup", deadline], replace_existing=True, misfire_grace_time=None,
            )
        LOGGER.info("%s", json.dumps({
            "event": "research_synchronization", "trigger": trigger, "observed_at": now.isoformat(),
            "outcome": report.get("outcome"), "error_classification": report.get("error_classification"),
            "retry_count": report.get("retry_count"), "lock_outcome": report.get("lock_outcome"),
            "pending_publication_origins": report.get("pending_publication_origins"),
            "next_followup": next_run.isoformat() if scheduled else None,
            "followup_window_exhausted": followup_needed and not scheduled,
        }))

    def stop(self):
        """Stop admitting work, allow a bounded grace period, then end a stuck worker."""
        with self.guard:
            self.stopping = True
            process = self.process
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
        if process is None:
            return False
        try:
            process.wait(timeout=self.schedule.shutdown_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            LOGGER.warning("Research synchronization worker terminated; reconcile committed evidence on restart.")
            return True
        return False


def configuration_status(workspace, policy):
    research = ResearchTarget.from_environment()
    archive = environment_target("FREIGHTIQ_FORECAST_SYNC_URL")
    writer = environment_target("FREIGHTIQ_RESEARCH_WORKER_URL")
    report = run_worker(research, archive, workspace, mode="dry-run", worker_target=writer, retry_policy=policy)
    if report["error_classification"] is not None:
        return {"configuration": "rejected", "reason": report["error_classification"]}
    try:
        with writer.connect() as connection:
            verify_archive_role(connection, writer, writer=True, combined=True)
    except (psycopg.Error, OSError, ValueError):
        return {"configuration": "rejected", "reason": "worker_target_unverified"}
    return {"configuration": "verified", "reason": report["outcome"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--enable", action="store_true", help="Start the foreground scheduler.")
    mode.add_argument("--check", action="store_true", help="Verify ledger and research credentials read-only.")
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--timezone", default=Schedule.zone)
    parser.add_argument("--daily-time", type=time.fromisoformat, default=Schedule.daily)
    parser.add_argument("--followup-minutes", type=int, default=Schedule.interval_minutes)
    parser.add_argument("--followup-window-minutes", type=int, default=Schedule.window_minutes)
    parser.add_argument("--shutdown-grace-seconds", type=float, default=Schedule.shutdown_seconds)
    parser.add_argument("--no-startup", action="store_true")
    parser.add_argument("--max-retries", type=int, default=RetryPolicy.max_retries)
    parser.add_argument("--retry-initial-seconds", type=float, default=RetryPolicy.initial_seconds)
    parser.add_argument("--retry-maximum-seconds", type=float, default=RetryPolicy.maximum_seconds)
    args = parser.parse_args(argv)
    if not (args.enable or args.check):
        print(json.dumps({"scheduler": "disabled"}))
        return 0
    if args.workspace is None or not args.workspace.is_dir():
        parser.error("Supply an existing research ledger directory with --workspace.")
    try:
        schedule = Schedule(
            args.timezone, args.daily_time, args.followup_minutes, args.followup_window_minutes,
            args.shutdown_grace_seconds, not args.no_startup,
            RetryPolicy(args.max_retries, args.retry_initial_seconds, args.retry_maximum_seconds),
        )
    except (ValueError, ZoneInfoNotFoundError) as error:
        parser.error(str(error))
    if args.check:
        report = configuration_status(args.workspace, schedule.retry)
        print(json.dumps(report))
        return int(report["configuration"] != "verified")

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    sync_scheduler = SyncScheduler(args.workspace.resolve(), schedule)
    stopped = Event()
    signals = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, "SIGBREAK"):
        signals.append(signal.SIGBREAK)

    def request_stop(signum, frame):
        stopped.set()

    handlers = {sig: signal.signal(sig, request_stop) for sig in signals}
    try:
        sync_scheduler.start()
        # A bounded wait lets Python dispatch Windows console signals while idle.
        while not stopped.wait(0.5):
            pass
    finally:
        sync_scheduler.stop()
        for sig, handler in handlers.items():
            signal.signal(sig, handler)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

