-- Run the entire file in one transaction as the schema owner.
SET LOCAL search_path = pg_catalog;
SELECT pg_advisory_xact_lock(7615156132001);

CREATE SCHEMA _freightiq_research_001;

CREATE TABLE _freightiq_research_001.ingestion_runs (
    ingestion_run_id uuid PRIMARY KEY,
    ledger_id text NOT NULL CHECK (btrim(ledger_id) <> ''),
    batch_kind text NOT NULL CHECK (batch_kind IN ('observations', 'execution_logs')),
    source_digest text NOT NULL CHECK (source_digest ~ '^[0-9a-f]{64}$'),
    revision_id text CHECK (revision_id ~ '^[0-9a-f]{32}$'),
    coverage_start date,
    coverage_end date,
    started_at timestamptz NOT NULL CHECK (isfinite(started_at)),
    completed_at timestamptz,
    rows_read bigint NOT NULL CHECK (rows_read >= 0),
    rows_inserted bigint NOT NULL CHECK (rows_inserted >= 0),
    rows_matched bigint NOT NULL CHECK (rows_matched >= 0),
    status text NOT NULL CHECK (status IN ('running', 'success', 'failed')),
    error_code text,
    error_detail text,
    source_manifest jsonb NOT NULL CHECK (jsonb_typeof(source_manifest) = 'object'),
    CONSTRAINT ingestion_coverage CHECK (
        (coverage_start IS NULL AND coverage_end IS NULL) OR
        (coverage_start IS NOT NULL AND coverage_end IS NOT NULL AND
         isfinite(coverage_start) AND isfinite(coverage_end) AND coverage_start <= coverage_end)
    ),
    CONSTRAINT ingestion_completion CHECK (
        (status = 'running' AND completed_at IS NULL) OR
        (status IN ('success', 'failed') AND completed_at IS NOT NULL AND
         isfinite(completed_at) AND completed_at >= started_at)
    ),
    CONSTRAINT ingestion_row_accounting CHECK (rows_matched <= rows_read AND rows_inserted <= rows_read - rows_matched),
    CONSTRAINT successful_ingestion_has_no_error CHECK (
        status <> 'success' OR (error_code IS NULL AND error_detail IS NULL)
    )
);
CREATE UNIQUE INDEX ingestion_successful_batch
    ON _freightiq_research_001.ingestion_runs (ledger_id, batch_kind, source_digest)
    WHERE status = 'success';
CREATE INDEX ingestion_runs_started_at ON _freightiq_research_001.ingestion_runs (started_at DESC);

CREATE TABLE _freightiq_research_001.synthetic_freight_observations (
    record_id text PRIMARY KEY,
    assessment_date date NOT NULL CHECK (isfinite(assessment_date) AND assessment_date >= DATE '2026-01-01'),
    scenario_id text NOT NULL,
    route_id text NOT NULL CHECK (btrim(route_id) <> ''),
    vessel_class text NOT NULL CHECK (btrim(vessel_class) <> ''),
    commodity text NOT NULL CHECK (btrim(commodity) <> ''),
    origin_port text NOT NULL CHECK (btrim(origin_port) <> ''),
    destination_port text NOT NULL CHECK (btrim(destination_port) <> ''),
    freight_rate_usd_per_tonne numeric NOT NULL CHECK (freight_rate_usd_per_tonne > 0 AND freight_rate_usd_per_tonne < 'Infinity'::numeric),
    route_distance_nm numeric NOT NULL CHECK (route_distance_nm > 0 AND route_distance_nm < 'Infinity'::numeric),
    bdi_proxy_value numeric NOT NULL CHECK (bdi_proxy_value > 0 AND bdi_proxy_value < 'Infinity'::numeric),
    bpi_proxy_value numeric NOT NULL CHECK (bpi_proxy_value > 0 AND bpi_proxy_value < 'Infinity'::numeric),
    rate_unit text NOT NULL CHECK (rate_unit = 'USD/DMT'),
    target_data_type text NOT NULL CHECK (target_data_type = 'synthetic'),
    index_data_type text NOT NULL CHECK (index_data_type = 'synthetic_proxy_not_historical_observation'),
    extreme_flag boolean NOT NULL,
    source_reference text NOT NULL CHECK (source_reference = 'FreightIQ simulated market extension'),
    assumptions_notes text NOT NULL CHECK (btrim(assumptions_notes) <> ''),
    generator_version text NOT NULL CHECK (generator_version = 'freightiq-sim-v2'),
    configuration_sha256 text NOT NULL CHECK (configuration_sha256 ~ '^[0-9a-f]{64}$'),
    historical_boundary_sha256 text NOT NULL CHECK (historical_boundary_sha256 ~ '^[0-9a-f]{64}$'),
    generation_lineage text NOT NULL,
    row_sha256 text NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    raw_payload jsonb NOT NULL,
    ingestion_run_id uuid NOT NULL REFERENCES _freightiq_research_001.ingestion_runs (ingestion_run_id),
    ingested_at timestamptz NOT NULL DEFAULT now() CHECK (isfinite(ingested_at)),
    CONSTRAINT observations_scenario_date UNIQUE (assessment_date, route_id, vessel_class, commodity),
    CONSTRAINT observations_scenario_identity CHECK (scenario_id = route_id || '/' || vessel_class || '/' || commodity),
    CONSTRAINT observations_record_identity CHECK (
        record_id = 'FIQ-SIM-V2-' || route_id || '-' || vessel_class || '-' || commodity || '-' ||
                    to_char(assessment_date::timestamp, 'YYYYMMDD')
    ),
    CONSTRAINT observations_lineage CHECK (
        generation_lineage = generator_version || ':' || configuration_sha256 || ':' || historical_boundary_sha256
    ),
    CONSTRAINT observations_payload_provenance CHECK (
        jsonb_typeof(raw_payload) = 'object' AND raw_payload @> jsonb_build_object(
            'generator_version', generator_version, 'configuration_sha256', configuration_sha256,
            'historical_boundary_sha256', historical_boundary_sha256, 'generation_lineage', generation_lineage,
            'scenario_identity', scenario_id, 'observation_date', to_char(assessment_date::timestamp, 'YYYY-MM-DD'),
            'target_data_type', target_data_type, 'index_data_type', index_data_type
        )
    )
);
CREATE INDEX observations_ingestion_run ON _freightiq_research_001.synthetic_freight_observations (ingestion_run_id);

CREATE TABLE _freightiq_research_001.pipeline_execution_logs (
    run_id uuid PRIMARY KEY,
    retry_of uuid CHECK (retry_of <> run_id),
    trigger text NOT NULL CHECK (btrim(trigger) <> ''),
    status text NOT NULL CHECK (status IN ('running', 'success', 'failed')),
    scheduled_at timestamptz NOT NULL CHECK (isfinite(scheduled_at)),
    started_at timestamptz NOT NULL CHECK (isfinite(started_at)),
    completed_at timestamptz,
    observation_cutoff date NOT NULL CHECK (isfinite(observation_cutoff)),
    forecast_origin date NOT NULL CHECK (isfinite(forecast_origin)),
    generated_observations bigint NOT NULL CHECK (generated_observations >= 0),
    forecast_rows bigint NOT NULL CHECK (forecast_rows >= 0),
    model_version text NOT NULL CHECK (btrim(model_version) <> ''),
    generator_version text NOT NULL CHECK (generator_version = 'freightiq-sim-v2'),
    validation_status text NOT NULL CHECK (validation_status IN ('pending', 'structural_pass', 'failed')),
    forecast_status text NOT NULL CHECK (forecast_status = 'RESEARCH_ONLY_UNAPPROVED_SIMULATION'),
    simulated_execution boolean NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    payload_sha256 text NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    ingested_at timestamptz NOT NULL DEFAULT now() CHECK (isfinite(ingested_at)),
    CONSTRAINT execution_origin CHECK (forecast_origin - observation_cutoff = 1),
    CONSTRAINT execution_completion CHECK (
        (status = 'running' AND completed_at IS NULL) OR
        (status IN ('success', 'failed') AND completed_at IS NOT NULL AND
         isfinite(completed_at) AND completed_at >= started_at)
    ),
    CONSTRAINT execution_payload_classification CHECK (
        payload @> jsonb_build_object('forecast_status', forecast_status)
    )
);
CREATE INDEX execution_logs_started_at ON _freightiq_research_001.pipeline_execution_logs (started_at DESC);

REVOKE ALL ON SCHEMA _freightiq_research_001 FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA _freightiq_research_001 FROM PUBLIC;

DO $verify$
BEGIN
    IF to_regnamespace('research') IS NULL THEN
        ALTER SCHEMA _freightiq_research_001 RENAME TO research;
        RETURN;
    END IF;

    -- Compare a fresh definition to every deployed relation, column, constraint and index.
    -- Compare definitions rather than accepting matching names. Role grants are independent.
    IF EXISTS (
        WITH relations AS (
            SELECT n.nspname, c.*
            FROM pg_class AS c JOIN pg_namespace AS n ON n.oid = c.relnamespace
            WHERE n.nspname IN ('research', '_freightiq_research_001')
        ), definitions AS (
            SELECT nspname, jsonb_build_array('relation', relname, relkind, relpersistence,
                    relrowsecurity, relforcerowsecurity, relispartition) AS definition
            FROM relations
            UNION ALL
            SELECT r.nspname, jsonb_build_array('column', r.relname, a.attnum, a.attname,
                    format_type(a.atttypid, a.atttypmod), a.attnotnull, a.attidentity, a.attgenerated,
                    a.attcollation, pg_get_expr(d.adbin, d.adrelid))
            FROM relations AS r JOIN pg_attribute AS a ON a.attrelid = r.oid
            LEFT JOIN pg_attrdef AS d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
            WHERE r.relkind NOT IN ('i', 'I') AND a.attnum > 0 AND NOT a.attisdropped
            UNION ALL
            SELECT r.nspname, jsonb_build_array('constraint', r.relname, c.conname,
                    c.convalidated, replace(pg_get_constraintdef(c.oid), r.nspname || '.', ''))
            FROM relations AS r JOIN pg_constraint AS c ON c.conrelid = r.oid
            UNION ALL
            SELECT r.nspname, jsonb_build_array('index', r.relname, i.indisvalid, i.indisready,
                    replace(pg_get_indexdef(r.oid), r.nspname || '.', ''))
            FROM relations AS r JOIN pg_index AS i ON i.indexrelid = r.oid
            UNION ALL
            SELECT r.nspname, jsonb_build_array('trigger', r.relname, t.tgname)
            FROM relations AS r JOIN pg_trigger AS t ON t.tgrelid = r.oid
            WHERE NOT t.tgisinternal
        )
        SELECT 1 FROM definitions GROUP BY definition HAVING count(DISTINCT nspname) <> 2
    ) THEN
        RAISE EXCEPTION 'Existing research schema is incompatible with research_001_ledger';
    END IF;

    DROP TABLE _freightiq_research_001.synthetic_freight_observations,
               _freightiq_research_001.pipeline_execution_logs,
               _freightiq_research_001.ingestion_runs;
    DROP SCHEMA _freightiq_research_001;
END
$verify$;
