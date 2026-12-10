"""Safely materialize one archived legacy snapshot into BottyRPG domain tables.

The default mode is a read-only dry run. --apply is required to write. The
legacy database is never contacted: this tool reads only legacy_import_rows
from the new BottyRPG database, and writes all normalized rows atomically.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from typing import Any

import asyncpg
from dotenv import load_dotenv

from scripts.import_legacy import target_dsn
from scripts.plan_legacy_materialization import build_report


NORMALIZED_TABLES = (
    "players", "player_legacy_progression", "rpg_guilds", "guild_memberships",
    "rpg_items", "player_inventory", "item_market_listings", "item_market_history",
    "hunting_profiles", "hunting_items", "hunting_market_listings",
    "hunting_market_offers", "player_pets", "guild_cities", "city_buffs",
    "city_defenses", "legacy_economy_events", "player_loot", "player_bans",
    "chess_player_ratings", "chess_matches", "player_children", "player_coupons",
    "player_reminders", "discord_server_settings", "player_settings", "help_requests",
    "economy_transactions",
)
REQUIRED_MIGRATIONS = {
    "0001_initial.sql", "0002_legacy_domain_schema.sql",
    "0003_archive_import_keys.sql", "0004_version_legacy_archive_rows.sql",
    "0005_legacy_coupon_key.sql", "0006_materialization_runs.sql",
}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)



def _decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _datetime(value: Any) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


def _uuid(value: Any) -> UUID | None:
    if value is None or isinstance(value, UUID):
        return value
    return UUID(str(value))

def _group(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        payload = row["payload"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        if not isinstance(payload, dict):
            raise ValueError(f"Archive payload for {row['source_table']} is not an object.")
        payload = dict(payload)
        if row["source_table"] == "children":
            payload["__archive_source_key"] = row["source_key"]
        grouped[row["source_table"]].append(payload)
    return grouped


def _check_profile_values(profiles: list[dict[str, Any]]) -> None:
    for row in profiles:
        user_id = row.get("user")
        if not isinstance(user_id, int) or user_id <= 0:
            raise ValueError(f"Profile has an invalid Discord user ID: {user_id!r}.")
        for field in ("money", "xp"):
            value = row.get(field)
            if value is not None and value < 0:
                raise ValueError(
                    f"Profile {user_id} has negative {field}={value}; "
                    "the normalized player balance/experience checks would reject it."
                )


async def _load_batch(connection: asyncpg.Connection, batch_id: int):
    batch = await connection.fetchrow(
        """SELECT id, source_fingerprint, status, report
           FROM legacy_import_batches WHERE id = $1 FOR UPDATE""",
        batch_id,
    )
    if batch is None:
        raise ValueError(f"Archive batch {batch_id} does not exist.")
    if batch["status"] != "imported":
        raise ValueError(f"Archive batch {batch_id} is not in imported status.")
    report = batch["report"]
    if isinstance(report, str):
        report = json.loads(report)
    counts = report.get("tables")
    if not isinstance(counts, dict):
        raise ValueError("Archive batch has no per-table count manifest.")
    rows = await connection.fetch(
        """SELECT source_table, source_key, payload
           FROM legacy_import_rows WHERE batch_id = $1
           ORDER BY source_table, source_key""",
        batch_id,
    )
    archived = [dict(row) for row in rows]
    preflight = build_report(
        batch_id, batch["source_fingerprint"], archived,
        {str(key): int(value) for key, value in counts.items()},
    )
    if not preflight["ready_for_normalization"]:
        raise ValueError(
            "Read-only preflight blocks normalization: "
            + _json({
                "blocking_reference_issues": preflight["blocking_reference_issues"],
                "archive_count_mismatches": preflight["archive_count_mismatches"],
                "unlisted_items_without_inventory":
                    preflight["expected_special_cases"]["unlisted_items_without_inventory"],
            })
        )
    tables = _group(archived)
    _check_profile_values(tables.get("profile", []))
    return batch, tables, preflight


async def _empty_target_check(connection: asyncpg.Connection) -> dict[str, int]:
    counts: dict[str, int] = {}
    for table in NORMALIZED_TABLES:
        count = await connection.fetchval(f'SELECT COUNT(*) FROM public."{table}"')
        counts[table] = int(count)
    populated = {table: count for table, count in counts.items() if count}
    if populated:
        raise ValueError(
            "Refusing to materialize into a database with existing normalized data: "
            + _json(populated)
        )
    return counts


async def _require_migrations(connection: asyncpg.Connection) -> None:
    exists = await connection.fetchval(
        "SELECT to_regclass('public.schema_migrations') IS NOT NULL"
    )
    if not exists:
        raise ValueError("Apply BottyRPG database migrations first.")
    applied = {
        row["version"]
        for row in await connection.fetch("SELECT version FROM schema_migrations")
    }
    missing = sorted(REQUIRED_MIGRATIONS - applied)
    if missing:
        raise ValueError("Destination is missing migrations: " + ", ".join(missing))


async def _insert_all(connection: asyncpg.Connection, tables: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    profiles = tables.get("profile", [])
    items = tables.get("allitems", [])
    item_by_id = {row["id"]: row for row in items}
    guild_by_legacy: dict[int, int] = {}
    city_by_name: dict[str, int] = {}

    # Players and their complete legacy progression.
    for row in profiles:
        user_id = row["user"]
        name = (row.get("name") or f"Player {user_id}")[:80]
        await connection.execute(
            """INSERT INTO players
               (discord_user_id, display_name, experience, coins, legacy_profile)
               VALUES($1, $2, $3, $4, $5::jsonb)""",
            user_id, name, max(int(row.get("xp") or 0), 0),
            max(int(row.get("money") or 0), 0), _json(row),
        )
        await connection.execute(
            """INSERT INTO player_legacy_progression
               (player_id, legacy_name, money, xp, pvpwins, money_booster,
                time_booster, luck_booster, marriage_user_id, background,
                legacy_guild_id, classes, deaths, completed, lovescore, guild_rank,
                backgrounds, puzzles, attack_multiplier, defense_multiplier,
                crates_common, crates_uncommon, crates_rare, crates_magic,
                crates_legendary, luck, god, favor, race, cv, reset_points,
                chocolates, trick_or_treat, easter_eggs, colour, badges, crates_mystery,
                source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,
                      $17,$18,$19,$20,$21,$22,$23,$24,$25,$26,$27,$28,$29,$30,
                      $31,$32,$33,$34,$35,$36,$37,$38::jsonb)""",
            user_id, row.get("name"), row.get("money"), row.get("xp"),
            row.get("pvpwins") or 0, row.get("money_booster") or 0,
            row.get("time_booster") or 0, row.get("luck_booster") or 0,
            row.get("marriage"), row.get("background"), row.get("guild"),
            row.get("class"), row.get("deaths") or 0, row.get("completed") or 0,
            row.get("lovescore") or 0, row.get("guildrank") or "Member",
            row.get("backgrounds"), row.get("puzzles") or 0, _decimal(row.get("atkmultiply")),
            _decimal(row.get("defmultiply")), row.get("crates_common") or 0,
            row.get("crates_uncommon") or 0, row.get("crates_rare") or 0,
            row.get("crates_magic") or 0, row.get("crates_legendary") or 0,
            _decimal(row.get("luck")), row.get("god"), row.get("favor") or 0,
            row.get("race"), row.get("cv"), row.get("reset_points") or 0,
            row.get("chocolates") or 0, row.get("trickortreat") or 0,
            row.get("eastereggs") or 0,
            None if row.get("colour") is None else str(row.get("colour")),
            row.get("badges"), row.get("crates_mystery") or 0, _json(row),
        )
        counts["players"] += 1
        counts["player_legacy_progression"] += 1

    # Guilds are inserted first; alliances are linked after all IDs exist.
    for row in tables.get("guild", []):
        result = await connection.fetchrow(
            """INSERT INTO rpg_guilds
               (legacy_guild_id, name, member_limit, leader_user_id, icon,
                bank_balance, wins, bank_limit, badges, badge, description,
                channel_id, upgrade_level, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
               RETURNING id""",
            row["id"], row["name"], row["memberlimit"], row.get("leader"),
            row.get("icon"), row.get("money") or 0, row.get("wins") or 0,
            row.get("banklimit") or 250000, row.get("badges"), row.get("badge"),
            row.get("description") or "No Description set yet", row.get("channel"),
            row.get("upgrade") or 1, _json(row),
        )
        guild_by_legacy[row["id"]] = result["id"]
        counts["guilds"] += 1
    for row in tables.get("guild", []):
        alliance = row.get("alliance")
        if alliance not in (None, 0) and alliance in guild_by_legacy:
            await connection.execute(
                "UPDATE rpg_guilds SET alliance_legacy_guild_id = $1 WHERE legacy_guild_id = $2",
                alliance, row["id"],
            )

    for row in profiles:
        legacy_guild = row.get("guild")
        if legacy_guild not in (None, 0) and legacy_guild in guild_by_legacy:
            await connection.execute(
                """INSERT INTO guild_memberships(player_id, guild_id, rank, source_payload)
                   VALUES($1,$2,$3,$4::jsonb)""",
                row["user"], guild_by_legacy[legacy_guild],
                row.get("guildrank") or "Member", _json(row),
            )
            counts["guild_memberships"] += 1

    # Equipment definitions, inventory rows and the equipment market.
    for row in items:
        await connection.execute(
            """INSERT INTO rpg_items
               (legacy_item_id, owner_id, name, value, item_type, damage, armor,
                signature, original_type, original_name, hand, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12::jsonb)""",
            row["id"], row.get("owner"), row["name"], row["value"], row["type"],
            _decimal(row["damage"]), _decimal(row["armor"]), row.get("signature"), row.get("original_type"),
            row.get("original_name"), row["hand"], _json(row),
        )
        counts["equipment_items"] += 1

    for row in tables.get("inventory", []):
        item = item_by_id.get(row.get("item"))
        owner_id = item.get("owner") if item else None
        await connection.execute(
            """INSERT INTO player_inventory
               (owner_id, item_key, legacy_inventory_id, legacy_item_id, equipped)
               VALUES($1,$2,$3,$4,$5)""",
            owner_id, f"legacy-inventory:{row['id']}", row["id"],
            row.get("item"), row["equipped"],
        )
        counts["inventory_links"] += 1

    for row in tables.get("market", []):
        item = item_by_id.get(row.get("item"))
        await connection.execute(
            """INSERT INTO item_market_listings
               (legacy_listing_id, legacy_item_id, seller_id, price, published_at, source_payload)
               VALUES($1,$2,$3,$4,$5,$6::jsonb)""",
            row["id"], row.get("item"), item.get("owner") if item else None,
            row["price"], _datetime(row.get("published")), _json(row),
        )
        counts["equipment_market_listings"] += 1

    for row in tables.get("market_history", []):
        await connection.execute(
            """INSERT INTO item_market_history
               (legacy_history_id, legacy_item_id, item_name, item_value, item_type,
                damage, armor, signature, price, occurred_at, legacy_offer_id, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12::jsonb)""",
            row["id"], row["item"], row["name"], row["value"], row["type"],
            _decimal(row["damage"]), _decimal(row["armor"]), row.get("signature"), row["price"],
            _datetime(row.get("timestamp")), row["offer"], _json(row),
        )
        counts["market_history"] += 1

    # Hunting progression, items, listings and offers.
    for row in tables.get("hunt_profile", []):
        await connection.execute(
            """INSERT INTO hunting_profiles(player_id, xp, hunts, wins, losses, source_payload)
               VALUES($1,$2,$3,$4,$5,$6::jsonb)""",
            row["user"], row["xp"], row["hunts"], row["wins"], row["losses"], _json(row),
        )
        counts["hunting_profiles"] += 1

    for row in tables.get("hunt_items", []):
        await connection.execute(
            """INSERT INTO hunting_items
               (legacy_item_id, owner_id, name, rarity, item_type, value, god_name,
                source_monster, created_at, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb)""",
            row["id"], row["owner"], row["name"], row["rarity"], row["item_type"],
            row["value"], row.get("god_name"), row["source_monster"],
            _datetime(row["created_at"]), _json(row),
        )
        counts["hunting_items"] += 1

    for row in tables.get("hunt_market", []):
        await connection.execute(
            """INSERT INTO hunting_market_listings
               (legacy_listing_id, legacy_item_id, seller_id, price, published_at, source_payload)
               VALUES($1,$2,$3,$4,$5,$6::jsonb)""",
            row["id"], row["item_id"], row["seller"], row["price"],
            _datetime(row["published"]), _json(row),
        )
        counts["hunting_market_listings"] += 1

    for row in tables.get("hunt_offers", []):
        await connection.execute(
            """INSERT INTO hunting_market_offers
               (legacy_offer_id, legacy_item_id, seller_id, buyer_id, price, created_at, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7::jsonb)""",
            row["id"], row["item_id"], row["seller"], row["buyer"],
            row["price"], _datetime(row["created_at"]), _json(row),
        )
        counts["hunting_market_offers"] += 1

    # Guild cities and their dependent buffs/defenses.
    for row in tables.get("city", []):
        result = await connection.fetchrow(
            """INSERT INTO guild_cities
               (legacy_city_name, guild_id, thief_building, raid_building,
                trade_building, adventure_building, tier, building_slots,
                building_slots_custom, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb) RETURNING id""",
            row["name"], guild_by_legacy[row["owner"]],
            row.get("thief_building") or 0, row.get("raid_building") or 0,
            row.get("trade_building") or 0, row.get("adventure_building") or 0,
            row.get("tier") or 1, row.get("building_slots") or 1,
            row.get("building_slots_custom") or False, _json(row),
        )
        city_by_name[row["name"]] = result["id"]
        counts["cities"] += 1

    for row in tables.get("city_buffs", []):
        await connection.execute(
            """INSERT INTO city_buffs
               (legacy_buff_id, city_id, buff_type, strength, started_at, expires_at, source, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8::jsonb)""",
            row["id"], city_by_name[row["city"]], row["buff_type"], _decimal(row["strength"]),
            _datetime(row["started_at"]), _datetime(row["expires_at"]), row.get("source"), _json(row),
        )
        counts["city_buffs"] += 1

    for row in tables.get("defenses", []):
        await connection.execute(
            """INSERT INTO city_defenses
               (legacy_defense_id, city_id, name, hp, defense, source_payload)
               VALUES($1,$2,$3,$4,$5,$6::jsonb)""",
            row["id"], city_by_name[row["city"]], row["name"], row["hp"],
            row["defense"], _json(row),
        )
        counts["city_defenses"] += 1

    # Remaining player and server domains.
    for row in tables.get("pets", []):
        await connection.execute(
            """INSERT INTO player_pets
               (player_id, name, image_url, food, drink, love, joy, last_updated_at, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb)""",
            row["user"], row["name"], row["image"], row["food"], row["drink"],
            row["love"], row["joy"], _datetime(row["last_update"]), _json(row),
        )
        counts["pets"] += 1

    for row in tables.get("transactions", []):
        await connection.execute(
            """INSERT INTO legacy_economy_events
               (legacy_transaction_id, from_user_id, to_user_id, subject, info, occurred_at, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7::jsonb)""",
            row["id"], row["from"], row["to"], row["subject"], row["info"],
            _datetime(row["timestamp"]), _json(row),
        )
        counts["economy_events"] += 1

    for row in tables.get("loot", []):
        await connection.execute(
            """INSERT INTO player_loot(legacy_loot_id, player_id, name, value, source_payload)
               VALUES($1,$2,$3,$4,$5::jsonb)""",
            row["id"], row["user"], row["name"], row["value"], _json(row),
        )
        counts["loot"] += 1

    for row in tables.get("bans", []):
        await connection.execute(
            "INSERT INTO player_bans(player_id, reason, source_payload) VALUES($1,$2,$3::jsonb)",
            row["user"], row.get("reason"), _json(row),
        )
        counts["bans"] += 1

    for row in tables.get("chess_players", []):
        await connection.execute(
            "INSERT INTO chess_player_ratings(player_id, rating, source_payload) VALUES($1,$2,$3::jsonb)",
            row["user"], row["elo"], _json(row),
        )
        counts["chess_ratings"] += 1

    for row in tables.get("chess_matches", []):
        await connection.execute(
            """INSERT INTO chess_matches
               (legacy_match_id, player1_id, player2_id, result, pgn, winner_id, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7::jsonb)""",
            row["id"], row.get("player1"), row.get("player2"), row["result"],
            row["pgn"], row.get("winner"), _json(row),
        )
        counts["chess_matches"] += 1

    for row in tables.get("children", []):
        source_key = row["__archive_source_key"]
        await connection.execute(
            """INSERT INTO player_children
               (legacy_child_key, mother_id, father_id, name, age, gender, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7::jsonb)""",
            source_key, row.get("mother"), row.get("father"), row.get("name"),
            row.get("age"), row.get("gender"), _json({k: v for k, v in row.items() if k != "__archive_source_key"}),
        )
        counts["children"] += 1

    for row in tables.get("coupon", []):
        await connection.execute(
            """INSERT INTO player_coupons
               (legacy_coupon_id, from_user_id, to_user_id, created_at, code, source_payload)
               VALUES($1,$2,$3,$4,$5,$6::jsonb)""",
            row["id"], row["from"], row.get("to"), _datetime(row.get("created_at")),
            row["code"], _json(row),
        )
        counts["coupons"] += 1

    for row in tables.get("reminders", []):
        await connection.execute(
            """INSERT INTO player_reminders
               (legacy_reminder_id, player_id, content, internal_id, ends_at,
                channel_id, starts_at, reminder_type, source_payload)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb)""",
            row["id"], row["user"], row["content"], _uuid(row.get("internal_id")),
            _datetime(row["end"]), row["channel"], _datetime(row["start"]), row["type"], _json(row),
        )
        counts["reminders"] += 1

    for row in tables.get("server", []):
        await connection.execute(
            """INSERT INTO discord_server_settings(server_id, command_prefix, source_payload)
               VALUES($1,$2,$3::jsonb)""",
            row["id"], row.get("prefix"), _json(row),
        )
        counts["server_settings"] += 1

    for row in tables.get("user_settings", []):
        await connection.execute(
            """INSERT INTO player_settings(player_id, locale, adventure_reminder, source_payload)
               VALUES($1,$2,$3,$4::jsonb)""",
            row["user"], row["locale"], row["adventure_reminder"], _json(row),
        )
        counts["player_settings"] += 1

    for row in tables.get("helpme", []):
        await connection.execute(
            "INSERT INTO help_requests(player_id, source_payload) VALUES($1,$2::jsonb)",
            row["id"], _json(row),
        )
        counts["help_requests"] += 1

    # Keep sequence-backed destination IDs ahead of imported identity values.
    for table in ("rpg_guilds", "rpg_items", "hunting_items", "guild_cities",
                  "city_buffs", "city_defenses", "legacy_economy_events",
                  "player_loot", "chess_matches", "player_children",
                  "player_coupons", "player_reminders"):
        await connection.execute(
            f"""SELECT setval(pg_get_serial_sequence('public.{table}', 'id'),
                       GREATEST(COALESCE((SELECT MAX(id) FROM public."{table}"), 1), 1),
                       EXISTS(SELECT 1 FROM public."{table}"))"""
        )

    return dict(counts)


async def run(batch_id: int, apply: bool) -> dict[str, Any]:
    load_dotenv()
    connection = await asyncpg.connect(target_dsn(os.environ), command_timeout=180)
    try:
        await _require_migrations(connection)
        async with connection.transaction():
            await connection.execute("SELECT pg_advisory_xact_lock(741923, 20261211)")
            batch, tables, preflight = await _load_batch(connection, batch_id)
            existing_run = await connection.fetchrow(
                "SELECT id, status FROM legacy_materialization_runs WHERE batch_id = $1",
                batch_id,
            )
            if existing_run:
                raise ValueError(
                    f"Archive batch {batch_id} was already materialized "
                    f"(run {existing_run['id']}, status {existing_run['status']})."
                )
            empty_counts = await _empty_target_check(connection)
            if not apply:
                return {
                    "mode": "dry_run",
                    "batch_id": batch_id,
                    "source_fingerprint": batch["source_fingerprint"],
                    "preflight": preflight,
                    "target_table_counts": empty_counts,
                    "writes_performed": False,
                    "note": "No normalized rows or materialization ledger entries were written.",
                }

            counts = await _insert_all(connection, tables)
            # Every normalized table count must match the read-only planner.
            expected = preflight["normalized_candidate_counts"]
            # _insert_all counts are named after the planner's candidate domains,
            # not after their physical destination table names.
            aliases = {
                "players": "players",
                "player_progression": "player_legacy_progression",
                "equipment_items": "equipment_items",
                "inventory_links": "inventory_links",
                "equipment_market_listings": "equipment_market_listings",
                "market_history": "market_history",
                "guilds": "guilds",
                "guild_memberships": "guild_memberships",
                "cities": "cities",
                "city_buffs": "city_buffs",
                "city_defenses": "city_defenses",
                "hunting_profiles": "hunting_profiles",
                "hunting_items": "hunting_items",
                "hunting_market_listings": "hunting_market_listings",
                "hunting_market_offers": "hunting_market_offers",
                "pets": "pets",
                "loot": "loot",
                "bans": "bans",
                "chess_ratings": "chess_ratings",
                "chess_matches": "chess_matches",
                "children": "children",
                "coupons": "coupons",
                "reminders": "reminders",
                "server_settings": "server_settings",
                "player_settings": "player_settings",
                "help_requests": "help_requests",
                "economy_events": "economy_events",
            }
            mismatches = {
                source_name: {
                    "expected": expected.get(source_name, 0),
                    "inserted": counts.get(target_name, 0),
                }
                for source_name, target_name in aliases.items()
                if expected.get(source_name, 0) != counts.get(target_name, 0)
            }
            if mismatches:
                raise ValueError("Normalized row-count reconciliation failed: " + _json(mismatches))

            final_counts = {
                table: int(await connection.fetchval(f'SELECT COUNT(*) FROM public."{table}"'))
                for table in NORMALIZED_TABLES
            }
            physical_tables = {
                "players": "players",
                "player_legacy_progression": "player_legacy_progression",
                "guilds": "rpg_guilds",
                "guild_memberships": "guild_memberships",
                "equipment_items": "rpg_items",
                "inventory_links": "player_inventory",
                "equipment_market_listings": "item_market_listings",
                "market_history": "item_market_history",
                "hunting_profiles": "hunting_profiles",
                "hunting_items": "hunting_items",
                "hunting_market_listings": "hunting_market_listings",
                "hunting_market_offers": "hunting_market_offers",
                "pets": "player_pets",
                "cities": "guild_cities",
                "city_buffs": "city_buffs",
                "city_defenses": "city_defenses",
                "economy_events": "legacy_economy_events",
                "loot": "player_loot",
                "bans": "player_bans",
                "chess_ratings": "chess_player_ratings",
                "chess_matches": "chess_matches",
                "children": "player_children",
                "coupons": "player_coupons",
                "reminders": "player_reminders",
                "server_settings": "discord_server_settings",
                "player_settings": "player_settings",
                "help_requests": "help_requests",
            }
            physical_mismatches = {
                table: {
                    "inserted": counts.get(domain_count, 0),
                    "stored": final_counts[table],
                }
                for domain_count, table in physical_tables.items()
                if counts.get(domain_count, 0) != final_counts[table]
            }
            if final_counts["economy_transactions"] != 0:
                physical_mismatches["economy_transactions"] = {
                    "inserted": 0,
                    "stored": final_counts["economy_transactions"],
                }
            if physical_mismatches:
                raise ValueError(
                    "Physical destination count reconciliation failed: "
                    + _json(physical_mismatches)
                )
            report = {
                "batch_id": batch_id,
                "source_fingerprint": batch["source_fingerprint"],
                "inserted_counts": counts,
                "normalized_table_counts": final_counts,
                "preflight_ready": True,
                "writes_performed": True,
            }
            await connection.execute(
                """INSERT INTO legacy_materialization_runs
                   (batch_id, source_fingerprint, status, report)
                   VALUES($1,$2,'completed',$3::jsonb)""",
                batch_id, batch["source_fingerprint"], _json(report),
            )
            return {"mode": "apply", **report}
    finally:
        await connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Dry-run or atomically materialize an archived legacy snapshot."
    )
    parser.add_argument("--batch-id", type=int, required=True)
    parser.add_argument(
        "--apply", action="store_true",
        help="Write normalized rows atomically. Omit for read-only dry run.",
    )
    args = parser.parse_args()
    try:
        report = asyncio.run(run(args.batch_id, apply=args.apply))
    except Exception as exc:
        print(f"Materialization stopped safely: {type(exc).__name__}: {exc}")
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
