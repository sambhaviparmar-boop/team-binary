from datetime import datetime
from unittest.mock import Mock, patch
import unittest

from FreightForcasting.simulated_live.automation.config import LOCAL_ZONE, WORKSPACE
from FreightForcasting.simulated_live.automation.scheduler import JOB_ID, build_scheduler, main, reconcile


class SchedulerTests(unittest.TestCase):
    def test_daily_schedule_and_misfire_settings(self):
        scheduler = build_scheduler()
        job = scheduler.get_job(JOB_ID)
        when = datetime(2026, 12, 6, 1, 0, tzinfo=LOCAL_ZONE)
        self.assertEqual(job.trigger.get_next_fire_time(None, when), datetime(2026, 12, 7, 0, 15, tzinfo=LOCAL_ZONE))
        self.assertEqual(job.max_instances, 1)
        self.assertEqual(job.misfire_grace_time, 3600)
        self.assertTrue(job.coalesce)
        self.assertFalse(scheduler.running)

    def test_misfire_and_daily_callback_reuse_pipeline(self):
        with patch("FreightForcasting.simulated_live.automation.scheduler.run_daily") as run:
            reconcile(WORKSPACE, "misfire")
            run.assert_called_once_with(WORKSPACE, trigger="misfire")

    def test_foreground_entry_catches_up_then_shuts_down(self):
        scheduler = Mock(running=True)
        scheduler.start.side_effect = KeyboardInterrupt
        with (patch("sys.argv", ["scheduler"]),
              patch("FreightForcasting.simulated_live.automation.scheduler.build_scheduler", return_value=scheduler),
              patch("FreightForcasting.simulated_live.automation.scheduler.reconcile") as catch_up):
            main()
        catch_up.assert_called_once_with(WORKSPACE, "startup")
        scheduler.start.assert_called_once()
        scheduler.shutdown.assert_called_once_with(wait=True)
