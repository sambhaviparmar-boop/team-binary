"""Exercise scheduler policy, process ownership and the full sealed handoff."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from psycopg.conninfo import make_conninfo

from FreightForcasting.simulated_live import inference
from FreightForcasting.simulated_live.automation import pipeline
from FreightForcasting.simulated_live.automation.config import LOCAL_ZONE, WORKSPACE as DEFAULT_WORKSPACE

# Scheduler integration can run entirely against a disposable ledger copy.
WORKSPACE = Path(os.environ.get("FREIGHTIQ_TEST_LEDGER_COPY", str(DEFAULT_WORKSPACE)))
from FreightForcasting.simulated_live.database import forecast_sync, sync, sync_health, sync_scheduler, sync_worker
from FreightForcasting.simulated_live.database.connection import ResearchTarget
from FreightForcasting.simulated_live.database.forecast_ledger_reader import read_synchronization_snapshot
from FreightForcasting.simulated_live.database.forecast_projection import ForecastProjection
from FreightForcasting.simulated_live.database.forecast_sync import _existing
from FreightForcasting.simulated_live.database.sync_lock import SyncBusy
from FreightForcasting.simulated_live.forecast_contract import RESEARCH_ONLY
from sprint3.optimization.freight_forecasting import published_forecast_adapter as adapter_module
from sprint3.validation import published_forecast_procurement_demo as demo
from test_forecast_schema import _role, fixture, verify_canonical


RETRY = sync_worker.RetryPolicy(0)
TERMINAL = {"synchronized", "up_to_date"}


def log_record(line):
    return json.loads(line[line.index("{"):])


def wait_for(predicate, seconds=55):
    limit = monotonic() + seconds
    while not predicate():
        if monotonic() >= limit:
            raise AssertionError("Timed out waiting for an isolated scheduler event.")
        sleep(0.05)


def worker_report(**overrides):
    return {"outcome": "up_to_date", "error_classification": None,
            "latest_finalized_forecast_origin": "2026-12-09", **overrides}


class SchedulerPolicyTests(unittest.TestCase):
    def test_disabled_cli_has_no_side_effects(self):
        output = io.StringIO()
        with patch.object(sync_scheduler, "SyncScheduler", side_effect=AssertionError("started")), \
             patch.object(sync_scheduler, "configuration_status", side_effect=AssertionError("connected")), \
             patch("sys.stdout", output):
            self.assertEqual(sync_scheduler.main([]), 0)
        self.assertEqual(json.loads(output.getvalue()), {"scheduler": "disabled"})

    def test_foreground_signal_stops_admission_and_drains(self):
        handlers = {}

        def install(signum, handler):
            previous = handlers.get(signum, sync_scheduler.signal.SIG_DFL)
            handlers[signum] = handler
            return previous

        class Interrupt:
            stopped = False

            def set(self):
                self.stopped = True

            def wait(self, timeout):
                if timeout > 1:
                    raise AssertionError("Foreground wait could delay console signals.")
                handlers[sync_scheduler.signal.SIGINT](sync_scheduler.signal.SIGINT, None)
                return self.stopped

        with patch.object(sync_scheduler.signal, "signal", side_effect=install), \
             patch.object(sync_scheduler, "Event", Interrupt), \
             patch.object(sync_scheduler, "SyncScheduler") as factory:
            self.assertEqual(sync_scheduler.main(["--enable", "--workspace", str(WORKSPACE)]), 0)
        factory.return_value.start.assert_called_once_with()
        factory.return_value.stop.assert_called_once_with()
        self.assertEqual(set(handlers.values()), {sync_scheduler.signal.SIG_DFL})

    def test_cron_coalesces_missed_days_and_startup_is_optional(self):
        now = datetime(2026, 12, 9, 1, tzinfo=LOCAL_ZONE)
        controller = sync_scheduler.SyncScheduler(WORKSPACE, clock=lambda: now)
        daily = controller.scheduler.get_job(sync_scheduler.DAILY)
        self.assertTrue(daily.coalesce)
        self.assertEqual(daily.max_instances, 1)
        self.assertIsNone(daily.misfire_grace_time)
        runs = []
        next_at = datetime(2026, 12, 6, 0, 30, tzinfo=LOCAL_ZONE)
        while next_at <= now:
            runs.append(next_at)
            next_at = daily.trigger.get_next_fire_time(next_at, now)
        self.assertEqual(len(runs), 4)
        self.assertEqual(runs[-1], datetime(2026, 12, 9, 0, 30, tzinfo=LOCAL_ZONE))
        self.assertEqual(controller.scheduler.get_job(sync_scheduler.STARTUP).trigger.run_date, now)
        ran = Event()
        with patch.object(sync_scheduler.SyncScheduler, "reconcile", side_effect=lambda _: ran.set()) as invoke:
            disabled_startup = sync_scheduler.SyncScheduler(WORKSPACE, sync_scheduler.Schedule(startup=False))
            self.addCleanup(disabled_startup.stop)
            self.assertIsNone(disabled_startup.scheduler.get_job(sync_scheduler.STARTUP))
            disabled_startup.scheduler.start(paused=True)
            disabled_startup.scheduler.modify_job(
                sync_scheduler.DAILY, next_run_time=datetime.now(LOCAL_ZONE) - timedelta(days=3),
            )
            disabled_startup.scheduler.resume()
            self.assertTrue(ran.wait(5))
            disabled_startup.stop()
            invoke.assert_called_once_with("daily")

    def test_delayed_publication_and_followups_end_at_window_boundary(self):
        now = datetime(2026, 12, 9, 0, 30, tzinfo=LOCAL_ZONE)
        clock = lambda: now
        deadline = now + timedelta(minutes=30)
        controller = sync_scheduler.SyncScheduler(WORKSPACE, sync_scheduler.Schedule(window_minutes=30), clock=clock)
        with self.assertLogs(sync_scheduler.LOGGER, "INFO") as logs:
            controller._finish("startup", deadline, worker_report(latest_finalized_forecast_origin="2026-12-08"))
            first = controller.scheduler.get_job(sync_scheduler.FOLLOWUP)
            self.assertEqual(first.trigger.run_date, now + timedelta(minutes=15))
            now = first.trigger.run_date
            controller.scheduler.remove_job(sync_scheduler.FOLLOWUP)
            controller._finish("followup", deadline, worker_report(pending_publication_origins=["2026-12-09"]))
            second = controller.scheduler.get_job(sync_scheduler.FOLLOWUP)
            self.assertEqual(second.trigger.run_date, deadline)
            now = second.trigger.run_date
            controller.scheduler.remove_job(sync_scheduler.FOLLOWUP)
            controller._finish("followup", deadline, worker_report(pending_publication_origins=["2026-12-09"]))
        self.assertTrue(log_record(logs.output[-1])["followup_window_exhausted"])
        self.assertIsNone(controller.scheduler.get_job(sync_scheduler.FOLLOWUP))
        with patch.object(sync_scheduler.subprocess, "Popen", side_effect=AssertionError("expired follow-up ran")):
            now += timedelta(seconds=1)
            controller.reconcile("followup", deadline)
        self.assertFalse(controller._eligible_followup(worker_report(), now))
        self.assertFalse(controller._eligible_followup(worker_report(error_classification="integrity"), now))


class SchedulerDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = fixture(WORKSPACE)
        cls.addClassCleanup(verify_canonical, cls.fx)
        cls.reader = _role(cls.fx.owner, cls.fx.admin.url, cls.fx.admin.system_id, cls.fx.canonical["cluster"], (
            "GRANT SELECT ON research.ingestion_runs, research.synthetic_freight_observations, "
            "research.pipeline_execution_logs, research.forecast_archive_runs, research.freight_forecasts TO {}",
        ))
        cls.env = {
            "FREIGHTIQ_RESEARCH_SYNC_URL": cls.fx.base_sync.url,
            "FREIGHTIQ_FORECAST_SYNC_URL": cls.fx.writer.url,
            "FREIGHTIQ_RESEARCH_WORKER_URL": cls.fx.worker.url,
            "FREIGHTIQ_CANONICAL_SYSTEM_ID": cls.fx.canonical["cluster"],
            "FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID": cls.fx.admin.system_id,
        }

    def setUp(self):
        self.fx.owner.execute("""
            TRUNCATE research.freight_forecasts, research.forecast_archive_runs,
                     research.synthetic_freight_observations, research.pipeline_execution_logs, research.ingestion_runs
        """)
        env = patch.dict(os.environ, self.env)
        env.start()
        self.addCleanup(env.stop)

    def controller(self, **kwargs):
        schedule = sync_scheduler.Schedule(retry=RETRY, **kwargs)
        controller = sync_scheduler.SyncScheduler(WORKSPACE, schedule)
        self.addCleanup(controller.stop)
        return controller

    def report(self, workspace=WORKSPACE, now=None):
        real_worker = sync_worker.run_worker
        with patch.object(sync_health, "run_worker", side_effect=lambda *a, **kw: real_worker(*a, **kw, now=now)):
            return sync_health.health_report(self.reader, self.reader, workspace, now=now, read_only_role=True)

    def facts(self):
        return self.fx.owner.execute("""
            SELECT (SELECT count(*) FROM research.synthetic_freight_observations),
                   (SELECT count(*) FROM research.pipeline_execution_logs),
                   (SELECT count(*) FROM research.freight_forecasts)
        """).fetchone()

    def worker(self, workspace=WORKSPACE, now=None):
        def run():
            return sync_worker.run_worker(
                self.fx.base_sync, self.fx.writer, workspace, mode="once", now=now,
                worker_target=self.fx.worker, retry_policy=RETRY,
            )

        if now is None:
            return run()
        with patch.object(sync, "_utc", return_value=now), patch.object(forecast_sync, "_utc", return_value=now):
            return run()

    def test_startup_reconciles_backlog_then_replays_without_new_history(self):
        owned = self.controller(window_minutes=0)
        self.assertEqual(sync_scheduler.configuration_status(WORKSPACE, RETRY)["configuration"], "verified")
        with self.assertLogs(sync_scheduler.LOGGER, "INFO") as first:
            owned.start()
            wait_for(lambda: bool(first.output))
        self.assertEqual(log_record(first.output[-1])["outcome"], "synchronized")
        before = self.facts()
        self.assertTrue(all(before))
        self.assertFalse(owned.stop())
        replay = self.controller(window_minutes=0)
        with self.assertLogs(sync_scheduler.LOGGER, "INFO") as second:
            replay.start()
            wait_for(lambda: bool(second.output))
        self.assertEqual(log_record(second.output[-1])["outcome"], "up_to_date")
        self.assertEqual(self.facts(), before)
        with patch.dict(os.environ, {"FREIGHTIQ_RESEARCH_HEALTH_URL": self.reader.url}, clear=True):
            os.environ.update({key: value for key, value in self.env.items() if key.endswith("_SYSTEM_ID")})
            output = io.StringIO()
            with patch("sys.stdout", output):
                self.assertEqual(sync_health.main(["--workspace", str(WORKSPACE)]), 0)
            health = json.loads(output.getvalue())
        self.assertEqual((health["schema_version"], health["state"]), (1, "HEALTHY"))
        self.assertIsNone(health["historical_lock_contention_count"])
        self.assertIsNone(health["historical_retry_count"])

    def test_outage_schedules_one_followup_that_recovers_and_rejects_canonical(self):
        controller = self.controller(startup=False)
        controller.scheduler.start(paused=True)
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))
            port = unused.getsockname()[1]
            unreachable = {name: make_conninfo(url, port=port, password="SECRET_OUTAGE_CANARY")
                           for name, url in self.env.items() if name.endswith("_URL")}
            with patch.dict(os.environ, unreachable), self.assertLogs(sync_scheduler.LOGGER, "INFO") as logs:
                controller.reconcile("daily")
                reader = replace(self.reader, url=make_conninfo(self.reader.url, port=port))
                health = sync_health.health_report(reader, reader, WORKSPACE, read_only_role=True)
        result = log_record(logs.output[-1])
        self.assertEqual(result["error_classification"], "transient_database")
        self.assertNotIn("SECRET_OUTAGE_CANARY", str(logs.output))
        self.assertEqual((health["state"], health["database_connectivity"]), ("UNAVAILABLE", "unavailable"))
        followup = controller.scheduler.get_job(sync_scheduler.FOLLOWUP)
        self.assertIsNotNone(followup)
        controller.scheduler.remove_job(sync_scheduler.FOLLOWUP)
        with self.assertLogs(sync_scheduler.LOGGER, "INFO") as resumed:
            controller.reconcile(*followup.args)
        self.assertEqual(log_record(resumed.output[-1])["outcome"], "synchronized")
        self.assertEqual(self.report()["state"], "HEALTHY")
        canonical = ResearchTarget(self.fx.canonical_url, self.fx.canonical["cluster"], self.fx.canonical["cluster"])
        rejected = sync_worker.run_worker(canonical, canonical, WORKSPACE, mode="once", worker_target=canonical, retry_policy=RETRY)
        self.assertEqual(rejected["error_classification"], "target_rejected")
        self.assertEqual(rejected["lock_outcome"], "not_acquired")
        no_writer = sync_health.health_report(self.fx.worker, self.fx.worker, WORKSPACE, read_only_role=True)
        self.assertEqual(no_writer["state"], "UNAVAILABLE")

    def blocked_command(self, signal_dir, release):
        script = """
import sys, time
from pathlib import Path
from FreightForcasting.simulated_live.database import sync_worker
from FreightForcasting.simulated_live.automation.config import WORKSPACE as DEFAULT_WORKSPACE
import os
WORKSPACE = Path(os.environ.get("FREIGHTIQ_TEST_LEDGER_COPY", str(DEFAULT_WORKSPACE)))
marker, release = map(Path, sys.argv[1:])
real_archive = sync_worker._archive
def pause(*args, **kwargs):
    marker.touch()
    deadline = time.monotonic() + 120
    while not release.exists():
        if time.monotonic() >= deadline:
            raise ValueError("fixture did not release worker")
        time.sleep(0.05)
    return real_archive(*args, **kwargs)
sync_worker._archive = pause
raise SystemExit(sync_worker.main(["--once", "--workspace", str(WORKSPACE), "--max-retries", "0"]))
"""
        return [sys.executable, "-B", "-c", script, str(signal_dir), str(release)]

    def test_concurrent_schedulers_and_manual_writer_then_graceful_drain(self):
        with TemporaryDirectory() as temp, ThreadPoolExecutor(1) as pool:
            marker, release = Path(temp) / "started", Path(temp) / "release"
            primary = self.controller(shutdown_seconds=45, window_minutes=0)
            snapshot = read_synchronization_snapshot(WORKSPACE)[0]
            primary.command = self.blocked_command(marker, release)
            primary.start()
            try:
                wait_for(marker.exists)
                running = self.report()
                self.assertTrue(running["workflow_lock_held"])
                self.assertEqual(running["reason"], "synchronization_running")
                rival = self.controller(window_minutes=0, startup=False)
                with self.assertLogs(sync_scheduler.LOGGER, "INFO") as outcome:
                    rival.reconcile("daily")
                self.assertEqual(log_record(outcome.output[-1])["lock_outcome"], "busy")
                self.assertIsNotNone(primary.process)
                with self.assertRaises(SyncBusy):
                    sync.synchronize(self.fx.base_sync, snapshot, "once")
                stopping = pool.submit(primary.stop)
                wait_for(lambda: primary.stopping)
            finally:
                release.touch()
            self.assertFalse(stopping.result(timeout=50))
            self.assertEqual(self.report()["state"], "HEALTHY")
            self.assertTrue(all(self.facts()))

    def test_shutdown_deadline_kills_child_and_startup_replays_partial_commit(self):
        with TemporaryDirectory() as temp:
            marker, release = Path(temp) / "started", Path(temp) / "release"
            primary = self.controller(shutdown_seconds=0.1)
            primary.command = self.blocked_command(marker, release)
            primary.start()
            wait_for(marker.exists)
            committed = self.facts()
            self.assertGreater(committed[0], 0)
            self.assertGreater(committed[1], 0)
            self.assertEqual(committed[2], 0)
            with self.assertLogs(sync_scheduler.LOGGER, "WARNING") as output:
                self.assertTrue(primary.stop())
            self.assertIn("worker terminated", output.output[-1])
            wait_for(lambda: self.report()["workflow_lock_held"] is False)
            resumed = self.controller(window_minutes=0)
            with self.assertLogs(sync_scheduler.LOGGER, "INFO") as replay_logs:
                resumed.start()
                wait_for(lambda: bool(replay_logs.output))
            record = log_record(replay_logs.output[-1])
            self.assertEqual(record["outcome"], "synchronized")
            self.assertEqual(self.facts()[:2], committed[:2])
            self.assertGreater(self.facts()[2], 0)
            self.assertEqual(self.report()["state"], "HEALTHY")
            self.assertEqual(self.worker()["outcome"], "up_to_date")

    def test_existing_publisher_handoff_and_missed_day_catchup(self):
        with TemporaryDirectory() as temp:
            workspace = Path(temp) / "rolling-copy"
            shutil.copytree(WORKSPACE, workspace)
            baseline, baseline_seals = read_synchronization_snapshot(workspace)
            baseline_db = self.worker(workspace)
            self.assertIn(baseline_db["outcome"], TERMINAL)
            self.assertEqual(self.report(workspace)["state"], "HEALTHY")
            next_origin = baseline.observations[-1]["assessment_date"] + timedelta(days=2)
            clock = datetime.combine(next_origin, sync_scheduler.Schedule.daily, LOCAL_ZONE).astimezone(timezone.utc)
            seen = []
            save_run = pipeline.save_run
            self_case = self

            class ClockType(type):
                def __instancecheck__(cls, value):
                    return isinstance(value, datetime)

            class Clock(datetime, metaclass=ClockType):
                @classmethod
                def now(cls, tz=None):
                    return clock.astimezone(tz) if tz is not None else clock.replace(tzinfo=None)

            def observe_while_active(path, execution):
                save_run(path, execution)
                if execution["status"] == "running" and not seen and any(
                    event["origin"] == next_origin.isoformat() and event["action"] == "published"
                    for event in execution["forecasts"]
                ):
                    current = self_case.report(workspace, now=clock)
                    seen.append(current)
                    self_case.assertEqual(current["reason"], "awaiting_publication", current)
                    self_case.assertIn(next_origin.isoformat(), current["pending_publication_origins"])
                    self_case.assertNotIn(next_origin.isoformat(), current["pending_archive_origins"])

            with patch.object(inference, "datetime", Clock), patch.object(pipeline, "utc_now", lambda: clock), \
                 patch.object(pipeline, "save_run", side_effect=observe_while_active):
                first_run = pipeline.run_daily(workspace)
            self.assertEqual((first_run["generated_observations"], first_run["forecast_rows"]), (12, 24))
            self.assertEqual(len(seen), 1)
            pending = self.report(workspace, now=clock)
            self.assertEqual(pending["reason"], "awaiting_archive", pending)
            self.assertEqual(pending["pending_archive_origins"], [next_origin.isoformat()])

            with patch("joblib.load", side_effect=AssertionError("archive consumption invoked inference")), \
                 patch.object(inference.DateIndependentInference, "__init__", side_effect=AssertionError("model instantiated")):
                synced = self.worker(workspace, now=clock)
                self.assertEqual(synced["outcome"], "synchronized", synced)
                self.assertEqual(synced["inserted"], {"observations": 12, "execution_logs": 1, "forecasts": 24})
                healthy = self.report(workspace, now=clock)
                self.assertEqual(healthy["state"], "HEALTHY", healthy)
                _, verified = read_synchronization_snapshot(workspace, now=clock)
                self.assertEqual(verified[:-1], baseline_seals)
                publication = verified[-1]
                self.assertEqual(publication.metadata["available_at"], datetime.fromisoformat(first_run["completed_at_utc"]))
                self.assertTrue(_existing(self.fx.owner, publication))
                self.assertEqual(len({row["scenario_id"] for row in publication.rows}), 12)
                self.assertEqual({row["horizon_days"] for row in publication.rows}, {30, 60})
                self.assertEqual({row["forecast_status"] for row in publication.rows}, {RESEARCH_ONLY})
                self.assertEqual(sum(key in row for row in publication.rows for key in ("q10", "q50", "q90")), 72)
                adapter = adapter_module.PublishedForecastAdapter(ForecastProjection(self.fx.reader))
                with patch.object(adapter_module, "datetime", Clock), \
                     patch.object(demo, "PLANNING_AS_OF", clock.astimezone(LOCAL_ZONE)):
                    for row in publication.rows:
                        record = adapter.select(
                            scenario=(row["route_id"], row["vessel_class"], row["commodity"]),
                            origin=next_origin, horizon_days=row["horizon_days"], planning_as_of=clock, mode="research",
                        )
                        self.assertEqual((record.forecast_id, record.q10, record.q50, record.q90),
                                         tuple(row[key] for key in ("forecast_id", "q10", "q50", "q90")))
                        self.assertEqual(record.manifest_sha256, publication.metadata["manifest_sha256"])
                        self.assertEqual(record.available_at, publication.metadata["available_at"])
                    panamax = demo.replay(adapter, vessel_class="Panamax")
                    capesize = demo.replay(adapter, vessel_class="Capesize")
                self.assertEqual((panamax["solver"]["status"], capesize["solver"]["status"]), ("OPTIMAL", "INFEASIBLE"))
                self.assertTrue(panamax["oracle"]["verified"] and capesize["oracle"]["verified"])

            clock += timedelta(days=2)
            with patch.object(inference, "datetime", Clock), patch.object(pipeline, "utc_now", lambda: clock):
                catchup = pipeline.run_daily(workspace)
            self.assertEqual((catchup["generated_observations"], catchup["forecast_rows"]), (24, 48))
            self.assertEqual(self.worker(workspace, now=clock)["inserted"],
                             {"observations": 24, "execution_logs": 1, "forecasts": 48})
            replay = self.worker(workspace, now=clock)
            self.assertEqual(replay["outcome"], "up_to_date")
            self.assertFalse(any(replay["inserted"].values()))
            _, final = read_synchronization_snapshot(workspace, now=clock)
            self.assertEqual(final[:len(verified)], verified)
            self.assertEqual(len(final), len(baseline_seals) + 3)
            for sealed in final[-2:]:
                self.assertTrue(_existing(self.fx.owner, sealed))
                self.assertEqual((len(sealed.rows), len({r["scenario_id"] for r in sealed.rows})), (24, 12))
            self.assertEqual(self.report(workspace, now=clock)["state"], "HEALTHY")
            self.assertIsNone(self.fx.owner.execute("SELECT to_regclass('public.forecast_distributions')").fetchone()[0])

            # The corrupted copy remains confined to the temporary workspace.
            seal = workspace / "manifests/forecasts" / f"{final[-1].metadata['forecast_origin']}.json"
            seal.write_text("{}", encoding="utf-8")
            self.assertEqual(self.report(workspace, now=clock)["state"], "CONFLICT")
            evidence = {
                "isolated_publication": next_origin.isoformat(), "observations": 12, "forecasts": 24,
                "quantile_values": 72, "manifest_sha256": publication.metadata["manifest_sha256"],
                "available_at": publication.metadata["available_at"].isoformat(),
                "status_transitions": [seen[0]["reason"], pending["reason"], healthy["state"], "CONFLICT"],
                "catch_up": {"origins": 2, "observations": 24, "forecasts": 48},
                "panamax": {"solver": panamax["solver"], "oracle": panamax["oracle"]},
                "capesize": {"solver": capesize["solver"], "oracle": capesize["oracle"]},
                "replayed_inserts": replay["inserted"], "forecast_distributions_relation": False,
            }
            print("PUBLISHER_HANDOFF", json.dumps(evidence, sort_keys=True), flush=True)

