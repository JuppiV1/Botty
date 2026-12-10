-- Track normalized materialization separately from the immutable raw archive.
-- The unique batch constraint prevents a snapshot from being materialized twice.
-- The row is created and completed in the same transaction as the materialization,
-- so a failed import leaves neither partial domain rows nor a false success marker.

CREATE TABLE IF NOT EXISTS legacy_materialization_runs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id BIGINT NOT NULL UNIQUE
        REFERENCES legacy_import_batches(id) ON DELETE RESTRICT,
    source_fingerprint CHAR(64) NOT NULL,
    status VARCHAR(20) NOT NULL
        CHECK (status IN ('completed')),
    report JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS legacy_materialization_runs_fingerprint_idx
    ON legacy_materialization_runs(source_fingerprint);
