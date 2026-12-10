"""Safe, lossless first-pass archive of the legacy PostgreSQL database.

Default mode is a read-only dry run. --apply is required to write to the NEW
BottyRPG database. The legacy source is always opened read-only.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlsplit

import asyncpg
from dotenv import load_dotenv


TABLE_KEYS: dict[str, tuple[str, ...]] = {
    "allitems": ("id",),
    "bans": ("user",),
    "chess_matches": ("id",),
    "chess_players": ("user",),
    "city": ("name",),
    "city_buffs": ("id",),
    "coupon": ("code",),
    "defenses": ("id",),
    "guild": ("id",),
    "helpme": ("id",),
    "hunt_items": ("id",),
    "hunt_market": ("id",),
    "hunt_offers": ("id",),
    "hunt_profile": ("user",),
    "inventory": ("id",),
    "loot": ("id",),
    "market": ("id",),
    "market_history": ("id",),
    "pets": ("user",),
    "profile": ("user",),
    "reminders": ("id",),
    "server": ("id",),
    "transactions": ("id",),
    "user_settings": ("user",),
}
SOURCE_TABLES = (
    "allitems", "bans", "chess_matches", "chess_players", "children",
    "city", "city_buffs", "coupon", "defenses", "guild", "helpme",
    "hunt_items", "hunt_market", "hunt_offers", "hunt_profile", "inventory",
    "loot", "market", "market_history", "pets", "profile",
    "profile_god_cleanup_backup_20261203", "reminders", "server",
    "transactions", "user_settings",
)


def jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if hasattr(value, "items"):
        return {str(key): jsonable(item) for key, item in value.items()}
    return str(value)


def canonical_json(value: Any) -> str:
    return json.dumps(
        jsonable(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def row_source_key(table: str, payload: dict[str, Any], occurrence: int) -> str:
    columns = TABLE_KEYS.get(table)
    if columns:
        return canonical_json([payload[column] for column in columns])
    digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    return f"sha256:{digest}:{occurrence}"


REQUIRED_ARCHIVE_MIGRATIONS = frozenset(
    {
        "0001_initial.sql",
        "0002_legacy_domain_schema.sql",
        "0003_archive_import_keys.sql",
        "0004_version_legacy_archive_rows.sql",
    }
)


def missing_archive_migrations(applied_versions: set[str]) -> list[str]:
    return sorted(REQUIRED_ARCHIVE_MIGRATIONS - applied_versions)


def target_dsn(environ: dict[str, str]) -> str:
    direct = environ.get("BOTTYRPG_DATABASE_URL", "").strip()
    if direct:
        return direct
    required = ("POSTGRES_PASSWORD",)
    missing = [key for key in required if not environ.get(key, "").strip()]
    if missing:
        raise ValueError("Set BOTTYRPG_DATABASE_URL or POSTGRES_PASSWORD for the new BottyRPG database.")
    host = environ.get("POSTGRES_HOST", "127.0.0.1")
    port = environ.get("POSTGRES_PORT", "5432")
    database = environ.get("POSTGRES_DB", "bottyrpg")
    user = environ.get("POSTGRES_USER", "bottyrpg")
    password = quote_plus(environ["POSTGRES_PASSWORD"])
    return f"postgresql://{quote_plus(user)}:{password}@{host}:{port}/{quote_plus(database)}"


def same_database(source_dsn: str, target_dsn_value: str) -> bool:
    source = urlsplit(source_dsn)
    target = urlsplit(target_dsn_value)
    return (
        (source.hostname or "").lower() == (target.hostname or "").lower()
        and (source.port or 5432) == (target.port or 5432)
        and source.path.lstrip("/") == target.path.lstrip("/")
    )


async def read_legacy_snapshot(source: asyncpg.Connection) -> tuple[dict[str, list[tuple[str, dict[str, Any]]]], str]:
    snapshot: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    fingerprint = hashlib.sha256()
    async with source.transaction(readonly=True):
        for table in SOURCE_TABLES:
            exists = await source.fetchval("SELECT to_regclass($1)", f"public.{table}")
            if exists is None:
                raise RuntimeError(f"Expected legacy table public.{table} is missing.")
            records = await source.fetch(f'SELECT * FROM public."{table}"')
            payloads = [jsonable(dict(record)) for record in records]
            payloads.sort(key=canonical_json)
            # Include empty tables and row counts in the snapshot fingerprint too.
            fingerprint.update(table.encode("utf-8"))
            fingerprint.update(b"\\0")
            fingerprint.update(str(len(payloads)).encode("ascii"))
            fingerprint.update(b"\\n")
            occurrences: defaultdict[str, int] = defaultdict(int)
            keyed_rows: list[tuple[str, dict[str, Any]]] = []
            for payload in payloads:
                canonical = canonical_json(payload)
                occurrence = occurrences[canonical]
                occurrences[canonical] += 1
                key = row_source_key(table, payload, occurrence)
                keyed_rows.append((key, payload))
                fingerprint.update(table.encode("utf-8"))
                fingerprint.update(b"\0")
                fingerprint.update(canonical.encode("utf-8"))
                fingerprint.update(b"\n")
            snapshot[table] = keyed_rows
    return snapshot, fingerprint.hexdigest()


async def run(apply: bool) -> dict[str, Any]:
    load_dotenv()
    source_dsn = os.environ.get("LEGACY_DATABASE_URL", "").strip()
    if not source_dsn:
        raise ValueError("Set LEGACY_DATABASE_URL to the old database connection string.")
    destination_dsn = target_dsn(os.environ)
    if same_database(source_dsn, destination_dsn):
        raise ValueError("Source and destination point to the same host, port, and database; refusing to continue.")

    source = await asyncpg.connect(source_dsn, command_timeout=120)
    destination = await asyncpg.connect(destination_dsn, command_timeout=120)
    try:
        await source.execute("SET default_transaction_read_only = on")
        source_identity = await source.fetchrow(
            "SELECT current_database() AS database, inet_server_addr()::text AS address, inet_server_port() AS port"
        )
        destination_identity = await destination.fetchrow(
            "SELECT current_database() AS database, inet_server_addr()::text AS address, inet_server_port() AS port"
        )
        if tuple(source_identity) == tuple(destination_identity):
            raise ValueError("Source and destination resolve to the same PostgreSQL database; refusing to continue.")
        migration_table_ready = await destination.fetchval(
            "SELECT to_regclass('public.schema_migrations') IS NOT NULL"
        )
        if not migration_table_ready:
            raise RuntimeError("BottyRPG migrations are not applied to the destination database.")
        applied_versions = {
            row["version"] for row in await destination.fetch("SELECT version FROM schema_migrations")
        }
        missing_versions = missing_archive_migrations(applied_versions)
        if missing_versions:
            raise RuntimeError(
                "Destination is missing required archive migrations: " + ", ".join(missing_versions)
            )
        archive_tables_ready = await destination.fetchval(
            "SELECT to_regclass('public.legacy_import_rows') IS NOT NULL "
            "AND to_regclass('public.legacy_import_batches') IS NOT NULL"
        )
        if not archive_tables_ready:
            raise RuntimeError("Destination archive tables are missing; apply BottyRPG migrations first.")

        snapshot, fingerprint = await read_legacy_snapshot(source)
        counts = {table: len(rows) for table, rows in snapshot.items()}
        total = sum(counts.values())
        report = {
            "mode": "apply" if apply else "dry_run",
            "source_database": source_identity["database"],
            "destination_database": destination_identity["database"],
            "source_fingerprint": fingerprint,
            "total_rows": total,
            "tables": counts,
            "normalized_import": False,
            "note": "This pass archives every source row losslessly. It does not activate player data in gameplay tables.",
        }
        if not apply:
            return report

        async with destination.transaction():
            batch_id = await destination.fetchval(
                """INSERT INTO legacy_import_batches
                   (source_label, source_fingerprint, status, report)
                   VALUES($1, $2, 'planned', $3::jsonb)
                   ON CONFLICT (source_fingerprint)
                   DO UPDATE SET source_label = EXCLUDED.source_label
                   RETURNING id""",
                os.environ.get("LEGACY_SOURCE_LABEL", "legacy-postgresql"),
                fingerprint,
                json.dumps(report),
            )
            for table, rows in snapshot.items():
                for source_key, payload in rows:
                    await destination.execute(
                        """INSERT INTO legacy_import_rows
                           (batch_id, source_table, source_key, payload)
                           VALUES($1, $2, $3, $4::jsonb)
                           ON CONFLICT (batch_id, source_table, source_key) DO NOTHING""",
                        batch_id,
                        table,
                        source_key,
                        canonical_json(payload),
                    )
            await destination.execute(
                """UPDATE legacy_import_batches
                   SET status = 'imported', report = $2::jsonb, completed_at = NOW()
                   WHERE id = $1""",
                batch_id,
                json.dumps({**report, "batch_id": batch_id, "archived_rows": total}),
            )
        return {**report, "batch_id": batch_id, "archived_rows": total}
    finally:
        await source.close()
        await destination.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Dry-run or archive the legacy Botty database.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the lossless archive into the new BottyRPG database. Omit for read-only dry run.",
    )
    args = parser.parse_args()
    try:
        report = asyncio.run(run(apply=args.apply))
    except Exception as exc:
        print(f"Import stopped safely: {type(exc).__name__}: {exc}")
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
