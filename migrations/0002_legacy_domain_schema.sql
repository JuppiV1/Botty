-- Expand BottyRPG to represent the audited legacy data without importing it.
-- This migration only creates destination structures. It does not connect to or alter
-- the legacy database and contains no player data.

ALTER TABLE players
    ADD COLUMN IF NOT EXISTS legacy_profile JSONB;

CREATE TABLE IF NOT EXISTS player_legacy_progression (
    player_id BIGINT PRIMARY KEY REFERENCES players(discord_user_id) ON DELETE CASCADE,
    legacy_name VARCHAR(255), money BIGINT, xp INTEGER,
    pvpwins BIGINT NOT NULL DEFAULT 0,
    money_booster BIGINT NOT NULL DEFAULT 0,
    time_booster BIGINT NOT NULL DEFAULT 0,
    luck_booster BIGINT NOT NULL DEFAULT 0,
    marriage_user_id BIGINT, background VARCHAR(255), legacy_guild_id INTEGER,
    classes TEXT[], deaths BIGINT NOT NULL DEFAULT 0,
    completed BIGINT NOT NULL DEFAULT 0, lovescore BIGINT NOT NULL DEFAULT 0,
    guild_rank VARCHAR(100), backgrounds TEXT[], puzzles BIGINT NOT NULL DEFAULT 0,
    attack_multiplier NUMERIC, defense_multiplier NUMERIC,
    crates_common BIGINT NOT NULL DEFAULT 0,
    crates_uncommon BIGINT NOT NULL DEFAULT 0,
    crates_rare BIGINT NOT NULL DEFAULT 0,
    crates_magic BIGINT NOT NULL DEFAULT 0,
    crates_legendary BIGINT NOT NULL DEFAULT 0,
    luck NUMERIC, god VARCHAR(255), favor BIGINT NOT NULL DEFAULT 0,
    race VARCHAR(100), cv BIGINT, reset_points BIGINT NOT NULL DEFAULT 0,
    chocolates INTEGER NOT NULL DEFAULT 0,
    trick_or_treat BIGINT NOT NULL DEFAULT 0,
    easter_eggs BIGINT NOT NULL DEFAULT 0,
    colour TEXT, badges BIT VARYING,
    crates_mystery BIGINT NOT NULL DEFAULT 0,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS rpg_guilds (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_guild_id INTEGER NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    member_limit BIGINT NOT NULL,
    leader_user_id BIGINT REFERENCES players(discord_user_id) ON DELETE SET NULL,
    icon TEXT, bank_balance BIGINT NOT NULL DEFAULT 0,
    wins BIGINT NOT NULL DEFAULT 0, bank_limit BIGINT NOT NULL DEFAULT 250000,
    badges TEXT[], badge TEXT,
    description TEXT NOT NULL DEFAULT 'No Description set yet',
    channel_id BIGINT, upgrade_level BIGINT NOT NULL DEFAULT 1,
    alliance_legacy_guild_id INTEGER REFERENCES rpg_guilds(legacy_guild_id) ON DELETE SET NULL,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS guild_memberships (
    player_id BIGINT PRIMARY KEY REFERENCES players(discord_user_id) ON DELETE CASCADE,
    guild_id BIGINT NOT NULL REFERENCES rpg_guilds(id) ON DELETE CASCADE,
    rank VARCHAR(100) NOT NULL DEFAULT 'Member',
    joined_at TIMESTAMPTZ,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS guild_memberships_guild_idx ON guild_memberships(guild_id);

CREATE TABLE IF NOT EXISTS rpg_items (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_item_id BIGINT NOT NULL UNIQUE,
    owner_id BIGINT REFERENCES players(discord_user_id) ON DELETE SET NULL,
    name VARCHAR(255) NOT NULL, value INTEGER NOT NULL,
    item_type VARCHAR(100) NOT NULL, damage NUMERIC NOT NULL DEFAULT 0,
    armor NUMERIC NOT NULL DEFAULT 0, signature TEXT,
    original_type VARCHAR(100), original_name VARCHAR(255),
    hand VARCHAR(50) NOT NULL,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS rpg_items_owner_idx ON rpg_items(owner_id);

-- Legacy inventory rows can have no owner when the source item owner is NULL.
-- Keep the normalized row and its stable source ID rather than dropping it.
ALTER TABLE player_inventory
    ALTER COLUMN owner_id DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS legacy_inventory_id BIGINT,
    ADD COLUMN IF NOT EXISTS legacy_item_id BIGINT REFERENCES rpg_items(legacy_item_id),
    ADD COLUMN IF NOT EXISTS equipped BOOLEAN NOT NULL DEFAULT FALSE;
CREATE UNIQUE INDEX IF NOT EXISTS player_inventory_legacy_inventory_uidx
    ON player_inventory(legacy_inventory_id) WHERE legacy_inventory_id IS NOT NULL;
-- The source inventory.item column is indexed but not unique; multiple inventory
-- rows may legally reference the same source item. Only the inventory row ID is unique.

CREATE TABLE IF NOT EXISTS item_market_listings (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_listing_id BIGINT NOT NULL UNIQUE,
    legacy_item_id BIGINT REFERENCES rpg_items(legacy_item_id),
    seller_id BIGINT REFERENCES players(discord_user_id) ON DELETE SET NULL,
    price BIGINT NOT NULL CHECK (price >= 0),
    published_at TIMESTAMPTZ,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS item_market_listings_seller_idx ON item_market_listings(seller_id);

CREATE TABLE IF NOT EXISTS item_market_history (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_history_id INTEGER NOT NULL UNIQUE,
    legacy_item_id BIGINT NOT NULL, item_name VARCHAR(255) NOT NULL,
    item_value INTEGER NOT NULL, item_type VARCHAR(100) NOT NULL,
    damage NUMERIC NOT NULL, armor NUMERIC NOT NULL, signature TEXT,
    price BIGINT NOT NULL, occurred_at TIMESTAMPTZ,
    legacy_offer_id BIGINT NOT NULL,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS hunting_profiles (
    player_id BIGINT PRIMARY KEY REFERENCES players(discord_user_id) ON DELETE CASCADE,
    xp BIGINT NOT NULL DEFAULT 0, hunts BIGINT NOT NULL DEFAULT 0,
    wins BIGINT NOT NULL DEFAULT 0, losses BIGINT NOT NULL DEFAULT 0,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS hunting_items (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_item_id BIGINT NOT NULL UNIQUE,
    owner_id BIGINT NOT NULL REFERENCES players(discord_user_id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL, rarity VARCHAR(100) NOT NULL,
    item_type VARCHAR(100) NOT NULL DEFAULT 'material',
    value BIGINT NOT NULL DEFAULT 1, god_name VARCHAR(255),
    source_monster VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS hunting_items_owner_idx ON hunting_items(owner_id);

CREATE TABLE IF NOT EXISTS hunting_market_listings (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_listing_id BIGINT NOT NULL UNIQUE,
    legacy_item_id BIGINT NOT NULL UNIQUE REFERENCES hunting_items(legacy_item_id),
    seller_id BIGINT NOT NULL REFERENCES players(discord_user_id) ON DELETE CASCADE,
    price BIGINT NOT NULL CHECK (price >= 0),
    published_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS hunting_market_offers (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_offer_id BIGINT NOT NULL UNIQUE,
    legacy_item_id BIGINT NOT NULL REFERENCES hunting_items(legacy_item_id),
    seller_id BIGINT NOT NULL REFERENCES players(discord_user_id) ON DELETE CASCADE,
    buyer_id BIGINT NOT NULL REFERENCES players(discord_user_id) ON DELETE CASCADE,
    price BIGINT NOT NULL CHECK (price >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE(legacy_item_id, buyer_id)
);

CREATE TABLE IF NOT EXISTS player_pets (
    player_id BIGINT PRIMARY KEY REFERENCES players(discord_user_id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL DEFAULT 'Kevin', image_url TEXT NOT NULL,
    food BIGINT NOT NULL DEFAULT 100, drink BIGINT NOT NULL DEFAULT 100,
    love BIGINT NOT NULL DEFAULT 100, joy BIGINT NOT NULL DEFAULT 100,
    last_updated_at TIMESTAMPTZ NOT NULL,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS guild_cities (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_city_name VARCHAR(255) NOT NULL UNIQUE,
    guild_id BIGINT NOT NULL REFERENCES rpg_guilds(id) ON DELETE CASCADE,
    thief_building INTEGER NOT NULL DEFAULT 0,
    raid_building INTEGER NOT NULL DEFAULT 0,
    trade_building INTEGER NOT NULL DEFAULT 0,
    adventure_building INTEGER NOT NULL DEFAULT 0,
    tier INTEGER NOT NULL DEFAULT 1,
    building_slots INTEGER NOT NULL DEFAULT 1,
    building_slots_custom BOOLEAN NOT NULL DEFAULT FALSE,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS city_buffs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_buff_id BIGINT NOT NULL UNIQUE,
    city_id BIGINT NOT NULL REFERENCES guild_cities(id) ON DELETE CASCADE,
    buff_type VARCHAR(100) NOT NULL, strength NUMERIC NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL, source VARCHAR(255),
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS city_defenses (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_defense_id INTEGER NOT NULL UNIQUE,
    city_id BIGINT NOT NULL REFERENCES guild_cities(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL, hp INTEGER NOT NULL, defense INTEGER NOT NULL,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

-- Preserve transaction source semantics. These IDs are not assumed to be players.
CREATE TABLE IF NOT EXISTS legacy_economy_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_transaction_id INTEGER NOT NULL UNIQUE,
    from_user_id BIGINT NOT NULL, to_user_id BIGINT NOT NULL,
    subject VARCHAR(255) NOT NULL, info TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS legacy_economy_events_from_idx
    ON legacy_economy_events(from_user_id, occurred_at);
CREATE INDEX IF NOT EXISTS legacy_economy_events_to_idx
    ON legacy_economy_events(to_user_id, occurred_at);

CREATE TABLE IF NOT EXISTS player_loot (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_loot_id INTEGER NOT NULL UNIQUE,
    player_id BIGINT NOT NULL REFERENCES players(discord_user_id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL, value BIGINT NOT NULL,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS player_bans (
    player_id BIGINT PRIMARY KEY, reason TEXT,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS chess_player_ratings (
    player_id BIGINT PRIMARY KEY, rating BIGINT NOT NULL DEFAULT 1000,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS chess_matches (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_match_id INTEGER NOT NULL UNIQUE,
    player1_id BIGINT, player2_id BIGINT,
    result VARCHAR(100) NOT NULL, pgn TEXT NOT NULL, winner_id BIGINT,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS player_children (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mother_id BIGINT, father_id BIGINT, name VARCHAR(255),
    age BIGINT, gender VARCHAR(100),
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS player_coupons (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_coupon_id INTEGER NOT NULL UNIQUE,
    from_user_id BIGINT NOT NULL, to_user_id BIGINT,
    created_at TIMESTAMPTZ, code VARCHAR(255) NOT NULL UNIQUE,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS player_reminders (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    legacy_reminder_id INTEGER NOT NULL UNIQUE,
    player_id BIGINT NOT NULL,
    content TEXT NOT NULL, internal_id UUID,
    ends_at TIMESTAMP NOT NULL, channel_id BIGINT NOT NULL,
    starts_at TIMESTAMP NOT NULL,
    reminder_type VARCHAR(100) NOT NULL DEFAULT 'reminder',
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS discord_server_settings (
    server_id BIGINT PRIMARY KEY, command_prefix VARCHAR(100),
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS player_settings (
    player_id BIGINT PRIMARY KEY REFERENCES players(discord_user_id) ON DELETE CASCADE,
    locale VARCHAR(50) NOT NULL DEFAULT 'en_US',
    adventure_reminder BOOLEAN NOT NULL DEFAULT FALSE,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS help_requests (
    player_id BIGINT PRIMARY KEY,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

-- Lossless archive for every source row, including historical backup tables.
CREATE TABLE IF NOT EXISTS legacy_import_rows (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id BIGINT REFERENCES legacy_import_batches(id) ON DELETE SET NULL,
    source_table VARCHAR(100) NOT NULL, source_key TEXT NOT NULL,
    payload JSONB NOT NULL, imported_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(source_table, source_key)
);
CREATE INDEX IF NOT EXISTS legacy_import_rows_table_idx
    ON legacy_import_rows(source_table);
