"""Read-only preflight for converting an archived legacy snapshot into game tables."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import defaultdict
from typing import Any

import asyncpg
from dotenv import load_dotenv

from scripts.import_legacy import target_dsn


def _payloads(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        payload = row["payload"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        if not isinstance(payload, dict):
            raise ValueError(f"Archive payload for {row['source_table']} is not a JSON object.")
        grouped[row["source_table"]].append(payload)
    return grouped


def _ids(rows: list[dict[str, Any]], column: str) -> set[Any]:
    return {row.get(column) for row in rows if row.get(column) is not None}


def build_report(
    batch_id: int,
    fingerprint: str,
    archived_rows: list[dict[str, Any]],
    expected_table_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    tables = _payloads(archived_rows)
    actual_counts = {name: len(rows) for name, rows in tables.items()}
    if expected_table_counts is None:
        expected_table_counts = actual_counts.copy()
    all_table_names = set(actual_counts) | set(expected_table_counts)
    counts = {
        name: actual_counts.get(name, 0)
        for name in sorted(all_table_names)
    }
    archive_count_mismatches = {
        name: {
            "expected": expected_table_counts.get(name, 0),
            "archived": actual_counts.get(name, 0),
        }
        for name in sorted(all_table_names)
        if expected_table_counts.get(name, 0) != actual_counts.get(name, 0)
    }

    profiles = tables.get("profile", [])
    items = tables.get("allitems", [])
    inventory = tables.get("inventory", [])
    market = tables.get("market", [])
    guilds = tables.get("guild", [])
    cities = tables.get("city", [])
    hunt_items = tables.get("hunt_items", [])
    hunt_market = tables.get("hunt_market", [])
    hunt_offers = tables.get("hunt_offers", [])
    chess_players = tables.get("chess_players", [])
    chess_matches = tables.get("chess_matches", [])

    profile_ids = _ids(profiles, "user")
    item_ids = _ids(items, "id")
    inventory_item_ids = _ids(inventory, "item")
    guild_ids = _ids(guilds, "id")
    city_names = _ids(cities, "name")
    hunt_item_ids = _ids(hunt_items, "id")
    chess_player_ids = _ids(chess_players, "user")

    issues: dict[str, int] = {}

    def record_issue(name: str, amount: int) -> None:
        if amount:
            issues[name] = amount

    record_issue(
        "equipment_owner_missing_profile",
        sum(1 for row in items if row.get("owner") is not None and row["owner"] not in profile_ids),
    )
    record_issue(
        "inventory_item_missing",
        sum(1 for row in inventory if row.get("item") is not None and row["item"] not in item_ids),
    )
    record_issue(
        "equipment_market_item_missing",
        sum(1 for row in market if row.get("item") is not None and row["item"] not in item_ids),
    )
    record_issue(
        "profile_guild_missing",
        sum(
            1
            for row in profiles
            if row.get("guild") not in (None, 0) and row["guild"] not in guild_ids
        ),
    )
    record_issue(
        "guild_leader_missing_profile",
        sum(
            1
            for row in guilds
            if row.get("leader") is not None and row["leader"] not in profile_ids
        ),
    )
    record_issue(
        "guild_alliance_missing",
        sum(
            1
            for row in guilds
            if row.get("alliance") not in (None, 0) and row["alliance"] not in guild_ids
        ),
    )
    record_issue(
        "city_owner_missing_guild",
        sum(1 for row in cities if row.get("owner") not in guild_ids),
    )
    record_issue(
        "city_buff_city_missing",
        sum(1 for row in tables.get("city_buffs", []) if row.get("city") not in city_names),
    )
    record_issue(
        "city_defense_city_missing",
        sum(1 for row in tables.get("defenses", []) if row.get("city") not in city_names),
    )
    record_issue(
        "hunting_profile_missing_player",
        sum(
            1
            for row in tables.get("hunt_profile", [])
            if row.get("user") not in profile_ids
        ),
    )
    record_issue(
        "hunting_item_owner_missing_player",
        sum(1 for row in hunt_items if row.get("owner") not in profile_ids),
    )
    record_issue(
        "hunting_listing_item_missing",
        sum(1 for row in hunt_market if row.get("item_id") not in hunt_item_ids),
    )
    record_issue(
        "hunting_listing_seller_missing",
        sum(1 for row in hunt_market if row.get("seller") not in profile_ids),
    )
    record_issue(
        "hunting_offer_item_missing",
        sum(1 for row in hunt_offers if row.get("item_id") not in hunt_item_ids),
    )
    record_issue(
        "hunting_offer_seller_missing",
        sum(1 for row in hunt_offers if row.get("seller") not in profile_ids),
    )
    record_issue(
        "hunting_offer_buyer_missing",
        sum(1 for row in hunt_offers if row.get("buyer") not in profile_ids),
    )
    record_issue(
        "pet_owner_missing_profile",
        sum(
            1
            for row in tables.get("pets", [])
            if row.get("user") not in profile_ids
        ),
    )
    record_issue(
        "loot_owner_missing_profile",
        sum(
            1
            for row in tables.get("loot", [])
            if row.get("user") not in profile_ids
        ),
    )
    record_issue(
        "player_setting_owner_missing_profile",
        sum(
            1
            for row in tables.get("user_settings", [])
            if row.get("user") not in profile_ids
        ),
    )
    record_issue(
        "chess_player1_missing_rating",
        sum(
            1
            for row in chess_matches
            if row.get("player1") is not None and row["player1"] not in chess_player_ids
        ),
    )
    record_issue(
        "chess_player2_missing_rating",
        sum(
            1
            for row in chess_matches
            if row.get("player2") is not None and row["player2"] not in chess_player_ids
        ),
    )
    record_issue(
        "chess_winner_missing_rating",
        sum(
            1
            for row in chess_matches
            if row.get("winner") is not None and row["winner"] not in chess_player_ids
        ),
    )

    market_item_ids = {row.get("item") for row in market if row.get("item") is not None}
    items_without_inventory = item_ids - inventory_item_ids
    listed_without_inventory = items_without_inventory & market_item_ids
    unlisted_without_inventory = items_without_inventory - market_item_ids
    unowned_market_listings = sum(
        1
        for row in market
        if row.get("item") in item_ids
        and next(
            (item.get("owner") for item in items if item.get("id") == row.get("item")),
            None,
        )
        is None
    )
    external_transaction_participants = sum(
        1
        for row in tables.get("transactions", [])
        if row.get("from") not in profile_ids or row.get("to") not in profile_ids
    )
    non_fk_reference_anomalies = {
        "children_with_unknown_mother": sum(
            1
            for row in tables.get("children", [])
            if row.get("mother") is not None and row["mother"] not in profile_ids
        ),
        "children_with_unknown_father": sum(
            1
            for row in tables.get("children", [])
            if row.get("father") is not None and row["father"] not in profile_ids
        ),
        "coupons_with_unknown_issuer": sum(
            1
            for row in tables.get("coupon", [])
            if row.get("from") is not None and row["from"] not in profile_ids
        ),
        "coupons_with_unknown_recipient": sum(
            1
            for row in tables.get("coupon", [])
            if row.get("to") is not None and row["to"] not in profile_ids
        ),
        "reminders_with_unknown_user": sum(
            1
            for row in tables.get("reminders", [])
            if row.get("user") is not None and row["user"] not in profile_ids
        ),
        "bans_without_profile": sum(
            1
            for row in tables.get("bans", [])
            if row.get("user") is not None and row["user"] not in profile_ids
        ),
        "help_requests_without_profile": sum(
            1
            for row in tables.get("helpme", [])
            if row.get("id") is not None and row["id"] not in profile_ids
        ),
    }

    normalized_counts = {
        "players": len(profiles),
        "player_progression": len(profiles),
        "equipment_items": len(items),
        "inventory_links": len(inventory),
        "equipment_market_listings": len(market),
        "market_history": len(tables.get("market_history", [])),
        "guilds": len(guilds),
        "guild_memberships": sum(
            1
            for row in profiles
            if row.get("guild") not in (None, 0) and row["guild"] in guild_ids
        ),
        "cities": len(cities),
        "city_buffs": len(tables.get("city_buffs", [])),
        "city_defenses": len(tables.get("defenses", [])),
        "hunting_profiles": len(tables.get("hunt_profile", [])),
        "hunting_items": len(hunt_items),
        "hunting_market_listings": len(hunt_market),
        "hunting_market_offers": len(hunt_offers),
        "pets": len(tables.get("pets", [])),
        "loot": len(tables.get("loot", [])),
        "bans": len(tables.get("bans", [])),
        "chess_ratings": len(chess_players),
        "chess_matches": len(chess_matches),
        "children": len(tables.get("children", [])),
        "coupons": len(tables.get("coupon", [])),
        "reminders": len(tables.get("reminders", [])),
        "server_settings": len(tables.get("server", [])),
        "player_settings": len(tables.get("user_settings", [])),
        "help_requests": len(tables.get("helpme", [])),
        "economy_events": len(tables.get("transactions", [])),
    }

    return {
        "mode": "read_only_materialization_preflight",
        "batch_id": batch_id,
        "source_fingerprint": fingerprint.strip(),
        "archived_rows": len(archived_rows),
        "expected_archived_rows": sum(expected_table_counts.values()),
        "source_table_counts": counts,
        "archive_count_mismatches": archive_count_mismatches,
        "normalized_candidate_counts": normalized_counts,
        "blocking_reference_issues": issues,
        "expected_special_cases": {
            "listed_items_without_inventory": len(listed_without_inventory),
            "unlisted_items_without_inventory": len(unlisted_without_inventory),
            "unlisted_items_without_inventory": len(unlisted_without_inventory),
            "market_listings_with_unowned_item": unowned_market_listings,
            "transactions_with_external_participants": external_transaction_participants,
            "non_fk_reference_anomalies": non_fk_reference_anomalies,
        },
        "ready_for_normalization": (
            not issues and not unlisted_without_inventory and not archive_count_mismatches
        ),
        "writes_performed": False,
        "notes": [
            "This is a read-only planning report; it does not create players or populate gameplay tables.",
            "Equipment-market listings are separate from inventory. Listed items may legitimately have no inventory link.",
            "Transaction participants are retained as raw IDs; external or former users are not automatically treated as broken player references.",
            "A later materializer must preserve the raw archive and reconcile every normalized target count before cutover.",
        ],
    }


async def run(batch_id: int) -> dict[str, Any]:
    load_dotenv()
    connection = await asyncpg.connect(target_dsn(os.environ), command_timeout=120)
    try:
        batch = await connection.fetchrow(
            """SELECT id, source_fingerprint, status, report
               FROM legacy_import_batches WHERE id = $1""",
            batch_id,
        )
        if batch is None:
            raise ValueError(f"Archive batch {batch_id} does not exist in this BottyRPG database.")
        if batch["status"] != "imported":
            raise ValueError(
                f"Archive batch {batch_id} has status {batch['status']!r}; only imported batches can be planned."
            )
        batch_report = batch["report"]
        if isinstance(batch_report, str):
            batch_report = json.loads(batch_report)
        expected_table_counts = batch_report.get("tables")
        if not isinstance(expected_table_counts, dict):
            raise ValueError(f"Archive batch {batch_id} has no verified per-table row counts.")
        rows = await connection.fetch(
            """SELECT source_table, payload
               FROM legacy_import_rows
               WHERE batch_id = $1
               ORDER BY source_table, source_key""",
            batch_id,
        )
        return build_report(
            batch_id,
            batch["source_fingerprint"],
            [dict(row) for row in rows],
            {str(name): int(count) for name, count in expected_table_counts.items()},
        )
    finally:
        await connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build a read-only normalization and reference preflight from an archived batch."
    )
    parser.add_argument("--batch-id", type=int, required=True)
    args = parser.parse_args()
    try:
        report = asyncio.run(run(args.batch_id))
    except Exception as exc:
        print(f"Preflight stopped safely: {type(exc).__name__}: {exc}")
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["ready_for_normalization"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
