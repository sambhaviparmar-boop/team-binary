-- New isolated research cluster only, after both migrations. Set secrets with psql \password.
BEGIN;
DO $$
BEGIN
    IF current_database() <> 'freightiq_research_test'
       OR to_regclass('public.freight_observations') IS NOT NULL THEN
        RAISE EXCEPTION 'Expected a dedicated research database';
    END IF;
END $$;
CREATE ROLE fiq_ledger LOGIN;
CREATE ROLE fiq_archive LOGIN;
CREATE ROLE fiq_worker LOGIN;
CREATE ROLE fiq_health LOGIN;
CREATE ROLE fiq_projection LOGIN;
GRANT USAGE ON SCHEMA research TO fiq_ledger, fiq_archive, fiq_worker, fiq_health, fiq_projection;
GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO fiq_ledger, fiq_archive, fiq_worker, fiq_health, fiq_projection;
GRANT SELECT, INSERT ON research.ingestion_runs, research.synthetic_freight_observations,
    research.pipeline_execution_logs TO fiq_ledger, fiq_worker;
GRANT SELECT, INSERT ON research.forecast_archive_runs, research.freight_forecasts TO fiq_archive, fiq_worker;
GRANT SELECT ON research.pipeline_execution_logs TO fiq_archive;
GRANT SELECT ON research.ingestion_runs, research.synthetic_freight_observations,
    research.pipeline_execution_logs, research.forecast_archive_runs, research.freight_forecasts TO fiq_health;
GRANT SELECT ON research.sprint3_forecast_projection TO fiq_projection;
COMMIT;
