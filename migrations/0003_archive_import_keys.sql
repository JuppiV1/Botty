-- Stable, repeat-safe source keys for tables without a legacy primary key.
CREATE UNIQUE INDEX IF NOT EXISTS legacy_import_batches_fingerprint_uidx
    ON legacy_import_batches(source_fingerprint);

ALTER TABLE player_children
    ADD COLUMN IF NOT EXISTS legacy_child_key TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS player_children_legacy_child_key_uidx
    ON player_children(legacy_child_key) WHERE legacy_child_key IS NOT NULL;
