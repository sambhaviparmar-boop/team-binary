"""Verify honest as-of selection and access to the calibrated-only projection."""

from datetime import timedelta
import unittest
from unittest.mock import patch

from psycopg import errors

from FreightForcasting.simulated_live.database.connection import ResearchTargetError
from FreightForcasting.simulated_live.database.forecast_projection import ForecastProjection
from FreightForcasting.automation.config import LOCAL_ZONE
from FreightForcasting.simulated_live.database.forecast_sync import archive_connection, synchronize_forecasts
from FreightForcasting.simulated_live.forecast_contract import RESEARCH_ONLY
from FreightForcasting.simulated_live.provider import SCENARIO_COLUMNS

from test_forecast_schema import empty_archive, fixture, verify_canonical


class ForecastProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = fixture()
        cls.addClassCleanup(verify_canonical, cls.fx)
        cls.projection = ForecastProjection(cls.fx.reader)

    def setUp(self):
        empty_archive(self.fx.owner)
        synchronize_forecasts(self.fx.writer, self.fx.publications)

    def request(self, batch, **changes):
        row = batch.rows[0]
        return self.projection.select(**({
            "scenario": tuple(row[k] for k in SCENARIO_COLUMNS), "origin": row["forecast_origin"],
            "horizon_days": row["horizon_days"], "planning_as_of": batch.metadata["available_at"],
        } | changes))

    def test_historical_and_latest_reads_are_lossless_without_inference(self):
        with patch("FreightForcasting.simulated_live.inference.DateIndependentInference.__init__",
                   side_effect=AssertionError("Projection tried to run model inference.")):
            for batch in (self.fx.publications[0], self.fx.publications[-1]):
                row = batch.rows[0]
                if batch.metadata["available_at"].astimezone(LOCAL_ZONE).date() != batch.metadata["forecast_origin"]:
                    with self.assertRaisesRegex(ValueError, "stale or future"):
                        self.request(batch)
                    continue
                selection = self.request(batch)
                for key in ("forecast_id", "q10", "q50", "q90", "generated_at_utc", "observation_cutoff",
                            "raw_quantile_crossing", "target_date"):
                    self.assertEqual(selection[key], row[key])
                self.assertEqual(selection["available_at"], batch.metadata["available_at"])
                self.assertEqual(selection["manifest_sha256"], batch.metadata["manifest_sha256"])
                self.assertEqual(selection["forecast_status"], RESEARCH_ONLY)
                self.assertFalse(selection["raw_endpoints_available"])
                self.assertTrue(all(key not in selection for key in ("q10_raw", "q50_raw", "q90_raw", "lane_id", "source_id")))
                with self.assertRaises(TypeError):
                    selection["q50"] = 0

    def test_availability_at_one_microsecond_before_and_at_finalized_event(self):
        for batch in self.fx.publications:
            available = batch.metadata["available_at"]
            self.assertGreaterEqual(available, batch.rows[0]["generated_at_utc"])
            if available.astimezone(LOCAL_ZONE).date() != batch.metadata["forecast_origin"]:
                with self.assertRaisesRegex(ValueError, "stale or future"):
                    self.request(batch)
            else:
                with self.assertRaisesRegex(ValueError, "No verified publication"):
                    self.request(batch, planning_as_of=available - timedelta(microseconds=1))
                self.assertEqual(self.request(batch)["availability_basis"], "original_run_completed")

    def test_rejects_unsupported_stale_operational_and_raw_requests(self):
        batch = self.fx.publications[-1]
        for kwargs, match in (
            ({"scenario": ("AUS-HYD-HLD", "Capesize", "thermal_coal")}, "Unsupported"),
            ({"scenario": ("AUS-HYD-DHAMRA", "Panamax", "thermal_coal")}, "Unsupported"),
            ({"horizon_days": 7}, "30- and 60"),
            ({"mode": "operational"}, "no operational admission"),
            ({"require_raw": True}, "unavailable"),
            ({"planning_as_of": batch.metadata["available_at"] + timedelta(days=1)}, "stale"),
            ({"planning_as_of": batch.metadata["available_at"].replace(tzinfo=None)}, "offset-aware"),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, match):
                self.request(batch, **kwargs)

    def test_incomplete_mixed_and_wrong_model_snapshots_are_rejected(self):
        batch = self.fx.publications[-1]
        origin = batch.metadata["forecast_origin"]
        record = batch.rows[0]["forecast_id"]
        owner = self.fx.owner
        owner.execute("UPDATE research.freight_forecasts SET calibration_checksum = %s WHERE forecast_id = %s",
                      ("0" * 64, record))
        with self.assertRaisesRegex(ValueError, "mixes forecast snapshots"):
            self.request(batch)
        owner.execute("UPDATE research.freight_forecasts SET calibration_checksum = %s WHERE forecast_origin = %s",
                      ("0" * 64, origin))
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.request(batch)
        owner.execute("DELETE FROM research.freight_forecasts WHERE forecast_id = %s", (record,))
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.request(batch)

    def test_projection_role_cannot_inspect_base_rows_or_write(self):
        batch = next(p for p in reversed(self.fx.publications)
                     if p.metadata["available_at"].astimezone(LOCAL_ZONE).date() == p.metadata["forecast_origin"])
        row = batch.rows[0]
        arguments = {"scenario": tuple(row[k] for k in SCENARIO_COLUMNS), "origin": row["forecast_origin"],
                     "horizon_days": row["horizon_days"], "planning_as_of": batch.metadata["available_at"]}
        for unauthorized in (self.fx.writer, self.fx.admin):
            with self.assertRaises(ResearchTargetError):
                ForecastProjection(unauthorized).select(**arguments)
        with archive_connection(self.fx.reader, writer=False) as connection:
            with self.assertRaises(errors.InsufficientPrivilege):
                connection.execute("SELECT * FROM research.freight_forecasts")
            with self.assertRaises((errors.InsufficientPrivilege, errors.ReadOnlySqlTransaction,
                                    errors.ObjectNotInPrerequisiteState)):
                connection.execute("DELETE FROM research.sprint3_forecast_projection")
