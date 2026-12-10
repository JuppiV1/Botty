"""End-to-end archive importer tests on isolated disposable PostgreSQL databases."""

import asyncio
import os
import unittest
from unittest.mock import patch

import asyncpg

from scripts.import_legacy import SOURCE_TABLES, run
from scripts.materialize_legacy import run as run_materializer


DATABASE_URL = os.environ.get("BOTTYRPG_TEST_DATABASE_URL")
SOURCE_DDL = {
    "allitems": "id BIGINT, owner BIGINT, name TEXT, value INTEGER, type TEXT, damage NUMERIC, armor NUMERIC, signature TEXT, original_type TEXT, original_name TEXT, hand TEXT",
    "bans": '"user" BIGINT',
    "chess_matches": "id INTEGER",
    "chess_players": '"user" BIGINT',
    "children": "mother BIGINT, father BIGINT, name TEXT",
    "city": "name TEXT",
    "city_buffs": "id BIGINT",
    "coupon": "code TEXT",
    "defenses": "id INTEGER",
    "guild": "id INTEGER",
    "helpme": "id BIGINT",
    "hunt_items": "id BIGINT",
    "hunt_market": "id BIGINT",
    "hunt_offers": "id BIGINT",
    "hunt_profile": '"user" BIGINT',
    "inventory": "id BIGINT",
    "loot": "id INTEGER",
    "market": "id BIGINT, item BIGINT, price INTEGER, published TIMESTAMPTZ",
    "market_history": "id INTEGER",
    "pets": '"user" BIGINT',
    "profile": '"user" BIGINT, name TEXT, money BIGINT, xp INTEGER',
    "profile_god_cleanup_backup_20261203": '"user" BIGINT, god TEXT',
    "reminders": "id INTEGER",
    "server": "id BIGINT",
    "transactions": "id INTEGER",
    "user_settings": '"user" BIGINT',
}


@unittest.skipUnless(DATABASE_URL, "requires disposable PostgreSQL test database")
class LegacyArchiveIntegrationTests(unittest.TestCase):
    def test_dry_run_apply_and_snapshot_versioning(self):
        async def exercise():
            from bottyrpg.db.migrations import MIGRATIONS_DIR

            admin = await asyncpg.connect(DATABASE_URL)
            source_name = "bottyrpg_legacy_archive_source_test"
            destination_name = "bottyrpg_legacy_archive_destination_test"
            source_url = DATABASE_URL.rsplit("/", 1)[0] + "/" + source_name
            destination_url = DATABASE_URL.rsplit("/", 1)[0] + "/" + destination_name
            source = None
            destination = None
            try:
                for database_name in (source_name, destination_name):
                    await admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
                    await admin.execute(f'CREATE DATABASE "{database_name}"')

                # Build a genuinely separate destination using every production migration.
                destination = await asyncpg.connect(destination_url)
                await destination.execute(
                    """CREATE TABLE schema_migrations (
                        version TEXT PRIMARY KEY,
                        applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )"""
                )
                for migration_path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                    async with destination.transaction():
                        await destination.execute(migration_path.read_text(encoding="utf-8"))
                        await destination.execute(
                            "INSERT INTO schema_migrations(version) VALUES($1)",
                            migration_path.name,
                        )

                source = await asyncpg.connect(source_url)
                for table in SOURCE_TABLES:
                    await source.execute(
                        f'CREATE TABLE public."{table}" ({SOURCE_DDL[table]})'
                    )
                await source.execute(
                    "INSERT INTO profile VALUES(706062156570820640, 'Archive Test', 500, 120)"
                )
                await source.execute("""INSERT INTO allitems VALUES(26, 706062156570820640, 'Dread Howlet', 232, 'Howlet', 88, 0, NULL, NULL, NULL, 'right')""")
                await source.execute("INSERT INTO market VALUES(1, 26, 400, NOW())")
                await source.execute("INSERT INTO children VALUES(NULL, NULL, 'Legacy Child')")
                await source.execute(
                    "INSERT INTO profile_god_cleanup_backup_20261203 VALUES(706062156570820640, 'Old God')"
                )
                await source.close()
                source = None

                env = {
                    "LEGACY_DATABASE_URL": source_url,
                    "BOTTYRPG_DATABASE_URL": destination_url,
                    "LEGACY_SOURCE_LABEL": "integration-test",
                }
                with patch.dict(os.environ, env, clear=False):
                    dry = await run(apply=False)
                    self.assertEqual(dry["total_rows"], 5)
                    self.assertEqual(dry["mode"], "dry_run")
                    self.assertEqual(
                        await destination.fetchval("SELECT COUNT(*) FROM legacy_import_batches"), 0
                    )

                    first = await run(apply=True)
                    second = await run(apply=True)
                    from scripts.plan_legacy_materialization import run as run_preflight

                    preflight = await run_preflight(first["batch_id"])
                    self.assertTrue(preflight["ready_for_normalization"])
                    self.assertFalse(preflight["writes_performed"])
                    self.assertEqual(preflight["expected_archived_rows"], 5)
                    self.assertEqual(
                        preflight["expected_special_cases"]["listed_items_without_inventory"],
                        1,
                    )

                    materialize_dry = await run_materializer(first["batch_id"], apply=False)
                    self.assertFalse(materialize_dry["writes_performed"])
                    self.assertEqual(
                        await destination.fetchval("SELECT COUNT(*) FROM players"), 0
                    )

                    materialized = await run_materializer(first["batch_id"], apply=True)
                    self.assertEqual(materialized["mode"], "apply")
                    self.assertEqual(
                        await destination.fetchval("SELECT COUNT(*) FROM players"), 1
                    )
                    self.assertEqual(
                        await destination.fetchval("SELECT COUNT(*) FROM rpg_items"), 1
                    )
                    self.assertEqual(
                        await destination.fetchval("SELECT COUNT(*) FROM item_market_listings"), 1
                    )
                    self.assertEqual(
                        await destination.fetchval("SELECT COUNT(*) FROM player_inventory"), 0
                    )
                    self.assertEqual(
                        await destination.fetchval("SELECT COUNT(*) FROM legacy_materialization_runs"), 1
                    )
                    self.assertEqual(
                        await destination.fetchval(
                            "SELECT COUNT(*) FROM player_children WHERE legacy_child_key IS NOT NULL"
                        ),
                        1,
                    )
                    with self.assertRaises(ValueError):
                        await run_materializer(first["batch_id"], apply=True)
                    self.assertEqual(first["archived_rows"], 5)
                    self.assertEqual(first["batch_id"], second["batch_id"])
                    self.assertEqual(
                        await destination.fetchval("SELECT COUNT(*) FROM legacy_import_rows"), 5
                    )
                    self.assertEqual(
                        await destination.fetchval(
                            "SELECT COUNT(*) FROM legacy_import_rows WHERE source_table = 'market'"
                        ),
                        1,
                    )

                    changed = await asyncpg.connect(source_url)
                    try:
                        await changed.execute("UPDATE profile SET money = 600")
                    finally:
                        await changed.close()
                    third = await run(apply=True)
                    self.assertNotEqual(first["source_fingerprint"], third["source_fingerprint"])
                    self.assertNotEqual(first["batch_id"], third["batch_id"])
                    with self.assertRaisesRegex(ValueError, "existing normalized data"):
                        await run_materializer(third["batch_id"], apply=True)
                    self.assertEqual(
                        await destination.fetchval(
                            """SELECT COUNT(*) FROM legacy_import_rows
                               WHERE source_table = 'profile' AND source_key = '[706062156570820640]'"""
                        ),
                        2,
                    )
                    self.assertEqual(
                        await destination.fetchval(
                            """SELECT payload->>'item' FROM legacy_import_rows
                               WHERE source_table = 'market'"""
                        ),
                        "26",
                    )
                    self.assertEqual(
                        await destination.fetchval(
                            """SELECT payload->>'god' FROM legacy_import_rows
                               WHERE source_table = 'profile_god_cleanup_backup_20261203'"""
                        ),
                        "Old God",
                    )
                    source_check = await asyncpg.connect(source_url)
                    try:
                        self.assertEqual(
                            await source_check.fetchval("SELECT money FROM profile"),
                            600,
                        )
                        self.assertEqual(
                            await source_check.fetchval("SELECT COUNT(*) FROM allitems"),
                            1,
                        )
                    finally:
                        await source_check.close()
            finally:
                if source is not None:
                    await source.close()
                if destination is not None:
                    await destination.close()
                for database_name in (source_name, destination_name):
                    await admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
                await admin.close()

        asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()
