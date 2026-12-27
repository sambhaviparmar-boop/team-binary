CREATE SCHEMA IF NOT EXISTS {{schema}};

CREATE TABLE IF NOT EXISTS {{schema}}.schema_migrations (
    version text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS {{schema}}.forecast_history (
    forecast_id uuid PRIMARY KEY,
    generated_at timestamptz NOT NULL,
    route_id text NOT NULL CHECK (length(route_id) BETWEEN 1 AND 64),
    vessel_class text NOT NULL CHECK (length(vessel_class) BETWEEN 1 AND 32),
    commodity text NOT NULL CHECK (length(commodity) BETWEEN 1 AND 64),
    forecast_origin date NOT NULL,
    forecast_horizon_days smallint NOT NULL CHECK (forecast_horizon_days IN (30, 60)),
    forecast_target date NOT NULL,
    q10_raw numeric(18, 8) NOT NULL,
    q50_raw numeric(18, 8) NOT NULL,
    q90_raw numeric(18, 8) NOT NULL,
    q10_calibrated numeric(18, 8) NOT NULL,
    q50 numeric(18, 8) NOT NULL,
    q90_calibrated numeric(18, 8) NOT NULL,
    rate_unit text NOT NULL CHECK (rate_unit = 'USD/DMT'),
    model_identity text NOT NULL,
    model_sha256 char(64) NOT NULL CHECK (model_sha256 ~ '^[0-9a-f]{64}$'),
    calibration_identity text NOT NULL,
    calibration_sha256 char(64),
    feature_cutoff_date date NOT NULL,
    data_source text NOT NULL,
    data_classification text NOT NULL,
    idempotency_key uuid NOT NULL UNIQUE,
    request_hash char(64) NOT NULL CHECK (request_hash ~ '^[0-9a-f]{64}$'),
    response_snapshot jsonb NOT NULL CHECK (jsonb_typeof(response_snapshot) = 'object'),
    CONSTRAINT forecast_history_target_date_ck
        CHECK (forecast_target = forecast_origin + forecast_horizon_days),
    CONSTRAINT forecast_history_feature_cutoff_ck
        CHECK (feature_cutoff_date <= forecast_origin),
    CONSTRAINT forecast_history_quantiles_ck CHECK (
        q10_raw > 0 AND q50_raw > 0 AND q90_raw > 0
        AND q10_calibrated > 0 AND q50 > 0 AND q90_calibrated > 0
        AND q10_raw < 'Infinity'::numeric AND q50_raw < 'Infinity'::numeric AND q90_raw < 'Infinity'::numeric
        AND q10_calibrated < 'Infinity'::numeric AND q50 < 'Infinity'::numeric AND q90_calibrated < 'Infinity'::numeric
        AND q10_raw <> 'NaN'::numeric AND q50_raw <> 'NaN'::numeric AND q90_raw <> 'NaN'::numeric
        AND q10_calibrated <> 'NaN'::numeric AND q50 <> 'NaN'::numeric AND q90_calibrated <> 'NaN'::numeric
        AND q10_raw <= q50_raw AND q50_raw <= q90_raw
        AND q10_calibrated <= q50 AND q50 <= q90_calibrated
    )
);

CREATE INDEX IF NOT EXISTS forecast_history_generated_at_idx
    ON {{schema}}.forecast_history (generated_at DESC, forecast_id DESC);
CREATE INDEX IF NOT EXISTS forecast_history_route_generated_idx
    ON {{schema}}.forecast_history (route_id, generated_at DESC);
CREATE INDEX IF NOT EXISTS forecast_history_vessel_generated_idx
    ON {{schema}}.forecast_history (vessel_class, generated_at DESC);
CREATE INDEX IF NOT EXISTS forecast_history_commodity_generated_idx
    ON {{schema}}.forecast_history (commodity, generated_at DESC);
CREATE INDEX IF NOT EXISTS forecast_history_horizon_generated_idx
    ON {{schema}}.forecast_history (forecast_horizon_days, generated_at DESC);
CREATE INDEX IF NOT EXISTS forecast_history_scenario_origin_idx
    ON {{schema}}.forecast_history (route_id, vessel_class, commodity, forecast_origin, generated_at DESC);
