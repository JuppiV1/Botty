-- Hunting progression and fully tradable Hunting rewards.
CREATE TABLE IF NOT EXISTS hunt_profile (
    "user" BIGINT PRIMARY KEY REFERENCES profile("user") ON DELETE CASCADE,
    xp BIGINT NOT NULL DEFAULT 0,
    hunts BIGINT NOT NULL DEFAULT 0,
    wins BIGINT NOT NULL DEFAULT 0,
    losses BIGINT NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS hunt_items (
    id BIGSERIAL PRIMARY KEY,
    owner BIGINT NOT NULL REFERENCES profile("user") ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    rarity VARCHAR(20) NOT NULL,
    item_type VARCHAR(30) NOT NULL DEFAULT 'material',
    value BIGINT NOT NULL DEFAULT 1 CHECK (value >= 1),
    god_name VARCHAR(50),
    source_monster VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS hunt_items_owner_idx ON hunt_items(owner);

CREATE TABLE IF NOT EXISTS hunt_market (
    id BIGSERIAL PRIMARY KEY,
    item_id BIGINT NOT NULL UNIQUE REFERENCES hunt_items(id) ON DELETE CASCADE,
    seller BIGINT NOT NULL REFERENCES profile("user") ON DELETE CASCADE,
    price BIGINT NOT NULL CHECK (price BETWEEN 1 AND 100000000),
    published TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS hunt_market_published_idx ON hunt_market(published);

CREATE TABLE IF NOT EXISTS hunt_offers (
    id BIGSERIAL PRIMARY KEY,
    item_id BIGINT NOT NULL REFERENCES hunt_items(id) ON DELETE CASCADE,
    seller BIGINT NOT NULL REFERENCES profile("user") ON DELETE CASCADE,
    buyer BIGINT NOT NULL REFERENCES profile("user") ON DELETE CASCADE,
    price BIGINT NOT NULL CHECK (price BETWEEN 0 AND 100000000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(item_id, buyer)
);
CREATE INDEX IF NOT EXISTS hunt_offers_buyer_idx ON hunt_offers(buyer);
