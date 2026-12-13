BEGIN;

-- Validation evidence is deliberately separate from operational candidates
-- and recommendation runs in migration 004.
CREATE SCHEMA IF NOT EXISTS sprint3_evidence;

CREATE TABLE IF NOT EXISTS sprint3_evidence.validation_runs (
    evidence_id TEXT PRIMARY KEY CHECK (evidence_id ~ '^[0-9a-f]{64}$'),
    mode TEXT NOT NULL CHECK (mode <> ''),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    classification TEXT NOT NULL DEFAULT 'non_operational_evidence'
        CHECK (classification = 'non_operational_evidence'),
    result JSONB NOT NULL,
    exports JSONB NOT NULL CHECK (jsonb_typeof(exports) = 'object')
);

CREATE INDEX IF NOT EXISTS validation_runs_mode_history
    ON sprint3_evidence.validation_runs (mode, recorded_at DESC);

COMMIT;
