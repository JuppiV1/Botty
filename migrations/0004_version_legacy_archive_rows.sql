-- Preserve every snapshot version of a legacy row.
-- The same source primary key may have changed between two backup snapshots;
-- each import batch must retain its own immutable payload.
ALTER TABLE legacy_import_rows
    DROP CONSTRAINT IF EXISTS legacy_import_rows_source_table_source_key_key;

CREATE UNIQUE INDEX IF NOT EXISTS legacy_import_rows_batch_source_key_uidx
    ON legacy_import_rows(batch_id, source_table, source_key);
