-- Initial BottyRPG schema. Designed independently; legacy import is a later phase.
CREATE TABLE IF NOT EXISTS players (
    discord_user_id BIGINT PRIMARY KEY CHECK (discord_user_id > 0),
    display_name VARCHAR(80) NOT NULL,
    level INTEGER NOT NULL DEFAULT 1 CHECK (level >= 1),
    experience BIGINT NOT NULL DEFAULT 0 CHECK (experience >= 0),
    coins BIGINT NOT NULL DEFAULT 0 CHECK (coins >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    legacy_payload JSONB
);

CREATE TABLE IF NOT EXISTS player_inventory (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id BIGINT NOT NULL REFERENCES players(discord_user_id) ON DELETE CASCADE,
    item_key VARCHAR(80) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(owner_id, item_key)
);
CREATE INDEX IF NOT EXISTS player_inventory_owner_idx ON player_inventory(owner_id);

CREATE TABLE IF NOT EXISTS economy_transactions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id BIGINT REFERENCES players(discord_user_id) ON DELETE SET NULL,
    target_id BIGINT REFERENCES players(discord_user_id) ON DELETE SET NULL,
    amount BIGINT NOT NULL CHECK (amount <> 0),
    reason VARCHAR(120) NOT NULL,
    idempotency_key UUID UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS economy_transactions_actor_idx ON economy_transactions(actor_id, created_at DESC);

CREATE TABLE IF NOT EXISTS legacy_import_batches (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_label VARCHAR(100) NOT NULL,
    source_fingerprint CHAR(64) NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('planned', 'dry_run', 'imported', 'failed')),
    report JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);
