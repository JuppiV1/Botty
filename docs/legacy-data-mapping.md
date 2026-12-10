# Legacy database audit and destination mapping

This document is based on the restored PostgreSQL backup and the complete schema export. It describes the destination model; it does not import data or connect to the old database.

## Verified source inventory

The restored snapshot contains 26 application tables plus the historical profile_god_cleanup_backup_20261203 table. Reported row counts:

| Source table | Rows |
|---|---:|
| profile | 9 |
| allitems | 441 |
| inventory | 440 |
| transactions | 469 |
| guild | 1 |
| hunt_profile | 2 |
| hunt_items | 5 |
| hunt_market | 1 |
| loot | 1 |
| market | 1 |
| All other audited application tables | 0 |

The allitems row with ID 26 is not an orphan: market.id=1 references market.item=26, and the item is Dread Howlet of Dusk, owned by Discord user ID 706062156570820640, listed for 400 coins. It is intentionally absent from ordinary inventory while listed. Preserve it as an item plus an active marketplace listing.

The hunting-market row is separate: hunt_market.item_id=3, seller 706062156570820640, price 100000. Do not mix the RPG equipment market with the hunting-material market.

## Source-to-destination mapping

| Legacy source | Destination | Notes |
|---|---|---|
| profile | players + player_legacy_progression | Preserve Discord ID as players.discord_user_id; retain every original field in source_payload |
| allitems | rpg_items | Preserve legacy item ID, owner, stats, signatures, original type/name and hand |
| inventory | player_inventory | Preserve the inventory row ID and equipped flag; derive owner from allitems; nullable source owners remain nullable; listed items may not have an inventory row |
| market | item_market_listings | Preserve listing ID, nullable item ID, price and publication time; seller comes from allitems.owner |
| market_history | item_market_history | Preserve item snapshot and offer reference without inventing relationships |
| transactions | legacy_economy_events | Preserve from/to/subject/info/timestamp verbatim; do not infer signed amounts or require sender/receiver to be current profiles |
| guild | rpg_guilds + guild_memberships | Preserve guild identity, leader, bank, wins, limits, badges, channel, upgrade and alliance |
| city | guild_cities | Source owner is a legacy guild ID |
| city_buffs | city_buffs | Preserve source buff ID; resolve source city name to guild_cities |
| defenses | city_defenses | Preserve source defense ID; resolve source city name to guild_cities |
| hunt_profile | hunting_profiles | Preserve hunting XP and win/loss counters |
| hunt_items | hunting_items | Preserve source item ID, owner, rarity, type, value, god and source monster |
| hunt_market | hunting_market_listings | Separate from equipment marketplace |
| hunt_offers | hunting_market_offers | Preserve buyer, seller, item and offered price |
| pets | player_pets | Preserve needs, image URL and last update |
| loot | player_loot | Preserve player-owned loot |
| bans | player_bans | Keep banned IDs even if they have no profile |
| chess_players | chess_player_ratings | Preserve rating |
| chess_matches | chess_matches | Preserve PGN, participants, result and winner |
| children | player_children | Preserve parent IDs and child attributes |
| coupon | player_coupons | Preserve serial ID as a non-unique attribute; code is the source primary key, issuer, recipient and timestamp |
| reminders | player_reminders | Preserve content, UUID, schedule, channel and type |
| server | discord_server_settings | Preserve server ID and prefix |
| user_settings | player_settings | Preserve locale and adventure reminder |
| helpme | help_requests | Preserve requester ID |
| profile_god_cleanup_backup_20261203 | legacy_import_rows | Preserve as historical raw rows, not active player progression |

Every imported source row must also be written to legacy_import_rows with its original table name, stable source key and complete JSON payload. This is the lossless recovery layer if a field mapping is incomplete.

## Important interpretation rules

- The source schema has 21 declared foreign-key relationships and additional uniqueness rules (including one active hunting-market listing per item and one offer per item/buyer). The destination model keeps important relationships explicit, but the importer must still report unresolved references instead of silently dropping them.
- Legacy transaction from/to IDs do not all match current profiles in the audit. They may represent system accounts or former users. The destination therefore stores them as raw IDs without player foreign keys.
- The legacy equipment market listing does not have a seller column. For that source table, the seller is derived from the referenced item's owner.
- Source profile.colour uses a custom PostgreSQL rgba type. Store a textual representation in the normalized column and preserve the original JSON representation in the raw payload.
- The source profile.class and profile.backgrounds are arrays; preserve their order.
- The profile cleanup backup is historical audit data. Do not overwrite active player god/favor/luck values with it.
- A zero-row source table still deserves a mapping or raw archive route; emptiness in this snapshot does not prove the feature will never be used.

## Migration safety sequence

1. Keep the original database and running Botty deployment unchanged.
2. Restore the verified backup into an isolated PostgreSQL instance.
3. Generate a deterministic source fingerprint and archive every row in legacy_import_rows.
4. Run a dry-run mapping report before writing normalized rows.
5. Import parents before dependent rows: players, guilds, items, then inventory/markets and other dependent domains.
6. Reconcile row counts, all balances, item ownership/equipment, both marketplaces, guild membership/bank, hunting stats, pets, and transaction history.
7. Make imports idempotent using source table + source key and an import-batch record.
8. Stop the old bot before any final cutover. Never let both applications write to the same economy.

The numbered migrations create destination tables only. They do not connect to or alter the old database.

## Lossless archive tool

`scripts/import_legacy.py` is the first import gate. It reads the source through a
read-only PostgreSQL transaction, snapshots all audited source tables (including
zero-row tables and the historical profile cleanup backup), generates a stable
fingerprint, and reports row counts. It defaults to dry-run and performs no writes.
It refuses to proceed if source and destination identify the same database.

After the destination migrations are applied, an explicit `--apply` writes every
source row to `legacy_import_rows` and records an import batch. The archive is
idempotent by source table and stable source key. This is a preservation layer,
not yet a gameplay import: it deliberately does not populate normalized player,
inventory, guild, or market tables. The separate normalized materializer is
documented below.


## Read-only normalization preflight

After archiving a snapshot, run `scripts/plan_legacy_materialization.py --batch-id ID`.
The tool reads only the archived payloads in the new database and reports candidate
normalized row counts, broken source references, and expected exceptions such as an
active equipment-market item without an inventory link. It performs no writes and
must report ready before normalization. Transaction participants outside the current
profile set are reported as a non-blocking legacy condition because the destination
stores them as raw IDs.

## Atomic normalized materializer

After preflight reports ready, `scripts/materialize_legacy.py --batch-id ID` performs
another read-only dry run. It reads only the archived batch in BottyRPG, checks that
all normalized target tables are empty, and validates the required migration set.
An explicit `--apply` then inserts the mapped domains in dependency order inside one
PostgreSQL transaction. It preserves the raw archive, uses the stable archive key for
source rows without primary keys, verifies both candidate-domain counts and physical
destination table counts, and records the completed batch in
`legacy_materialization_runs`. The unique batch constraint prevents duplicate
materialization; the empty-target guard prevents merging snapshots into an existing
game economy.

This path is tested against synthetic disposable PostgreSQL databases in CI. It has
not yet been run against the owner's real archive. Do not use `--apply` with real
player data or production until the actual batch's dry-run report and mappings have
been separately reviewed.
