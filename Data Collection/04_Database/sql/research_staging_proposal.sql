-- Standalone Sprint 3 research proposal. Not migration 004.
-- Use only in a disposable database pending approval.
BEGIN;
CREATE SCHEMA IF NOT EXISTS sprint3_research;

CREATE TABLE IF NOT EXISTS sprint3_research.source_snapshots (
    sha256 TEXT PRIMARY KEY CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    filename TEXT NOT NULL CHECK (filename IN ('vessels.csv', 'demurrage_costs.csv')),
    manifest JSONB NOT NULL CHECK (
        jsonb_typeof(manifest) = 'object'
        AND (manifest->>'data_classification') IS NOT DISTINCT FROM 'research_only'
        AND (manifest->>'verification_status') IS NOT DISTINCT FROM 'unverified'
        AND (manifest->>'sha256') IS NOT DISTINCT FROM sha256
        AND (manifest->>'original_filename') IS NOT DISTINCT FROM filename
    )
);

CREATE TABLE IF NOT EXISTS sprint3_research.raw_observations (
    snapshot_sha256 TEXT NOT NULL REFERENCES sprint3_research.source_snapshots(sha256) ON DELETE RESTRICT,
    source_row INTEGER NOT NULL CHECK (source_row > 0),
    payload JSONB NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    PRIMARY KEY (snapshot_sha256, source_row)
);
COMMIT;
