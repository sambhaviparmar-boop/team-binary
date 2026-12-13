-- Apply after research_001, as the schema owner, inside one transaction.
SET LOCAL search_path = pg_catalog;
SELECT pg_advisory_xact_lock(7615156132001);
CREATE SCHEMA _freightiq_forecast_002;

CREATE TABLE _freightiq_forecast_002.forecast_archive_runs (
    ingestion_run_id uuid PRIMARY KEY,
    forecast_origin date NOT NULL CHECK (isfinite(forecast_origin)),
    publication_run_id uuid NOT NULL,
    availability_run_id uuid NOT NULL,
    availability_basis text NOT NULL CHECK (availability_basis IN ('original_run_completed', 'recovery_run_completed')),
    available_at timestamptz NOT NULL CHECK (isfinite(available_at)),
    manifest_sha256 text NOT NULL CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$'),
    seal_sha256 text NOT NULL CHECK (seal_sha256 ~ '^[0-9a-f]{64}$'),
    csv_sha256 text NOT NULL CHECK (csv_sha256 ~ '^[0-9a-f]{64}$'),
    json_sha256 text NOT NULL CHECK (json_sha256 ~ '^[0-9a-f]{64}$'),
    configuration_sha256 text NOT NULL CHECK (configuration_sha256 ~ '^[0-9a-f]{64}$'),
    historical_boundary_sha256 text NOT NULL CHECK (historical_boundary_sha256 ~ '^[0-9a-f]{64}$'),
    started_at timestamptz NOT NULL CHECK (isfinite(started_at)),
    completed_at timestamptz NOT NULL CHECK (isfinite(completed_at) AND completed_at >= started_at),
    status text NOT NULL CHECK (status IN ('success', 'failed')),
    rows_inserted smallint NOT NULL,
    error_code text,
    UNIQUE (ingestion_run_id, forecast_origin, publication_run_id),
    CHECK ((status = 'success' AND rows_inserted = 24 AND error_code IS NULL) OR
           (status = 'failed' AND rows_inserted = 0 AND btrim(coalesce(error_code, '')) <> ''))
);
CREATE UNIQUE INDEX forecast_archive_successful_origin
    ON _freightiq_forecast_002.forecast_archive_runs (forecast_origin) WHERE status = 'success';
CREATE UNIQUE INDEX forecast_archive_successful_manifest
    ON _freightiq_forecast_002.forecast_archive_runs (manifest_sha256) WHERE status = 'success';

CREATE TABLE _freightiq_forecast_002.freight_forecasts (
    forecast_id text PRIMARY KEY CHECK (forecast_id ~ '^FIQ-FORECAST-[0-9a-f]{64}$'),
    scenario_id text NOT NULL,
    route_id text NOT NULL CHECK (btrim(route_id) <> ''),
    vessel_class text NOT NULL CHECK (btrim(vessel_class) <> ''),
    commodity text NOT NULL CHECK (btrim(commodity) <> ''),
    origin_port text NOT NULL CHECK (btrim(origin_port) <> ''),
    destination_port text NOT NULL CHECK (btrim(destination_port) <> ''),
    forecast_origin date NOT NULL CHECK (isfinite(forecast_origin)),
    observation_cutoff date NOT NULL CHECK (observation_cutoff = forecast_origin - 1),
    target_date date NOT NULL CHECK (target_date = forecast_origin + horizon_days),
    horizon_days smallint NOT NULL CHECK (horizon_days IN (30, 60)),
    q10 numeric NOT NULL,
    q50 numeric NOT NULL,
    q90 numeric NOT NULL,
    freight_rate_unit text NOT NULL CHECK (freight_rate_unit = 'USD/DMT'),
    raw_quantile_crossing boolean NOT NULL,
    model_version text NOT NULL CHECK (btrim(model_version) <> ''),
    model_checksum text NOT NULL CHECK (model_checksum ~ '^[0-9a-f]{64}$'),
    calibration_version smallint NOT NULL CHECK (calibration_version > 0),
    calibration_checksum text NOT NULL CHECK (calibration_checksum ~ '^[0-9a-f]{64}$'),
    input_snapshot_checksum text NOT NULL CHECK (input_snapshot_checksum ~ '^[0-9a-f]{64}$'),
    data_source_classification text NOT NULL CHECK (data_source_classification = 'UNVERIFIED_OFFLINE_OBSERVATIONS'),
    data_provider_version text NOT NULL CHECK (btrim(data_provider_version) <> ''),
    generator_version text NOT NULL CHECK (generator_version = 'freightiq-sim-v2'),
    scheduled_at timestamptz NOT NULL CHECK (isfinite(scheduled_at)),
    generated_at_utc timestamptz NOT NULL CHECK (isfinite(generated_at_utc)),
    publication_run_id uuid NOT NULL REFERENCES research.pipeline_execution_logs (run_id),
    execution_kind text NOT NULL CHECK (btrim(execution_kind) <> ''),
    simulated_execution boolean NOT NULL,
    forecast_status text NOT NULL CHECK (forecast_status = 'RESEARCH_ONLY_UNAPPROVED_SIMULATION'),
    ingestion_run_id uuid NOT NULL,
    publication_index smallint NOT NULL CHECK (publication_index BETWEEN 0 AND 23),
    row_sha256 text NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    published_payload jsonb NOT NULL CHECK (jsonb_typeof(published_payload) = 'object'),
    ingested_at timestamptz NOT NULL DEFAULT now() CHECK (isfinite(ingested_at)),
    CHECK (0 < q10 AND q10 <= q50 AND q50 <= q90 AND q90 < 'Infinity'::numeric),
    CHECK (scenario_id = route_id || '/' || vessel_class || '/' || commodity),
    FOREIGN KEY (ingestion_run_id, forecast_origin, publication_run_id)
        REFERENCES _freightiq_forecast_002.forecast_archive_runs (ingestion_run_id, forecast_origin, publication_run_id),
    UNIQUE (forecast_origin, scenario_id, horizon_days),
    UNIQUE (ingestion_run_id, publication_index)
);
CREATE INDEX research_forecast_target ON _freightiq_forecast_002.freight_forecasts (scenario_id, target_date);

CREATE VIEW _freightiq_forecast_002.sprint3_forecast_projection WITH (security_barrier = true) AS
    SELECT f.forecast_id, f.scenario_id, f.route_id, f.vessel_class, f.commodity, f.origin_port, f.destination_port,
           f.forecast_origin, f.observation_cutoff, f.target_date, f.horizon_days, f.q10, f.q50, f.q90,
           'USD'::text AS currency, f.freight_rate_unit, f.raw_quantile_crossing,
           false AS raw_endpoints_available, f.model_version, f.model_checksum, f.calibration_version,
           f.calibration_checksum, f.input_snapshot_checksum, f.data_source_classification, f.data_provider_version,
           f.generator_version, b.configuration_sha256, b.historical_boundary_sha256, f.forecast_status,
           f.scheduled_at, f.generated_at_utc, f.publication_run_id, f.execution_kind, f.simulated_execution,
           b.available_at, b.availability_basis, b.manifest_sha256
    FROM _freightiq_forecast_002.freight_forecasts AS f
    JOIN _freightiq_forecast_002.forecast_archive_runs AS b USING (ingestion_run_id)
    WHERE b.status = 'success' AND f.forecast_status = 'RESEARCH_ONLY_UNAPPROVED_SIMULATION';

REVOKE ALL ON ALL TABLES IN SCHEMA _freightiq_forecast_002 FROM PUBLIC;

DO $verify$
BEGIN
    IF to_regclass('research.forecast_archive_runs') IS NULL AND
       to_regclass('research.freight_forecasts') IS NULL AND
       to_regclass('research.sprint3_forecast_projection') IS NULL THEN
        ALTER TABLE _freightiq_forecast_002.forecast_archive_runs SET SCHEMA research;
        ALTER TABLE _freightiq_forecast_002.freight_forecasts SET SCHEMA research;
        ALTER VIEW _freightiq_forecast_002.sprint3_forecast_projection SET SCHEMA research;
        DROP SCHEMA _freightiq_forecast_002;
        RETURN;
    END IF;

    IF EXISTS (
        WITH bases AS (
            SELECT c.oid, c.relname, c.relkind, c.reloptions, c.relpersistence, c.relrowsecurity, n.nspname
            FROM pg_class AS c JOIN pg_namespace AS n ON n.oid = c.relnamespace
            WHERE n.nspname IN ('research', '_freightiq_forecast_002')
              AND c.relname IN ('forecast_archive_runs', 'freight_forecasts', 'sprint3_forecast_projection')
        ), defs AS (
            SELECT nspname, jsonb_build_array('relation', relname, relkind, reloptions, relpersistence, relrowsecurity,
                    CASE WHEN relkind = 'v' THEN pg_get_viewdef(oid) END) AS def FROM bases
            UNION ALL
            SELECT b.nspname, jsonb_build_array('column', b.relname, a.attnum, a.attname, format_type(a.atttypid,a.atttypmod),
                    a.attnotnull, a.attidentity, a.attgenerated, a.attcollation, pg_get_expr(d.adbin,d.adrelid))
            FROM bases AS b JOIN pg_attribute AS a ON a.attrelid = b.oid
            LEFT JOIN pg_attrdef AS d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
            WHERE a.attnum > 0 AND NOT a.attisdropped
            UNION ALL
            SELECT b.nspname, jsonb_build_array('constraint', b.relname, c.conname, c.convalidated, pg_get_constraintdef(c.oid))
            FROM bases AS b JOIN pg_constraint AS c ON c.conrelid = b.oid
            UNION ALL
            SELECT b.nspname, jsonb_build_array('index', b.relname, i.indisvalid, i.indisready, pg_get_indexdef(i.indexrelid))
            FROM bases AS b JOIN pg_index AS i ON i.indrelid = b.oid
            UNION ALL
            SELECT b.nspname, jsonb_build_array('trigger', b.relname, t.tgname)
            FROM bases AS b JOIN pg_trigger AS t ON t.tgrelid = b.oid WHERE NOT t.tgisinternal
        )
        SELECT 1 FROM defs GROUP BY replace(def::text, '_freightiq_forecast_002.', 'research.')
        HAVING count(DISTINCT nspname) <> 2
    ) THEN
        RAISE EXCEPTION 'Existing forecast archive is incompatible with research_002_forecasts';
    END IF;

    DROP VIEW _freightiq_forecast_002.sprint3_forecast_projection;
    DROP TABLE _freightiq_forecast_002.freight_forecasts, _freightiq_forecast_002.forecast_archive_runs;
    DROP SCHEMA _freightiq_forecast_002;
END
$verify$;
