"""End-to-end tests for the lossless archive importer on disposable PostgreSQL."""

import asyncio
import os
import unittest
from unittest.mock import patch

import asyncpg

from scripts.import_legacy import SOURCE_TABLES, run


DATABASE_URL = os.environ.get("BOTTYRPG_TEST_DATABASE_URL")
SOURCE_DDL = {
    "allitems": "id BIGINT",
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
    "market": "id BIGINT, item BIGINT",
    "market_history": "id INTEGER",
    "pets": '"user" BIGINT',
    "profile": '"user" BIGINT, name TEXT, money BIGINT',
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
            admin = await asyncpg.connect(DATABASE_URL)
            # Prepare the destination exactly as a fresh BottyRPG deployment would.
            from bottyrpg.db.migrations import MIGRATIONS_DIR

            async with admin.transaction():
                await admin.execute(
                    """CREATE TABLE IF NOT EXISTS schema_migrations (
                        version TEXT PRIMARY KEY,
                        applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )"""
                )
            for migration_path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                async with admin.transaction():
                    already_applied = await admin.fetchval(
                        "SELECT EXISTS(SELECT 1 FROM schema_migrations WHERE version = $1)",
                        migration_path.name,
                    )
                    if not already_applied:
                        await admin.execute(migration_path.read_text(encoding="utf-8"))
                        await admin.execute(
                            "INSERT INTO schema_migrations(version) VALUES($1)",
                            migration_path.name,
                        )

            source_name = "bottyrpg_legacy_archive_test"
            await admin.execute(f'DROP DATABASE IF EXISTS "{source_name}" WITH (FORCE)')
            await admin.execute(f'CREATE DATABASE "{source_name}"')
            source_url = DATABASE_URL.rsplit("/", 1)[0] + "/" + source_name
            source = await asyncpg.connect(source_url)
            try:
                for table in SOURCE_TABLES:
                    await source.execute(
                        f'CREATE TABLE public."{table}" ({SOURCE_DDL[table]})'
                    )
                await source.execute(
                    "INSERT INTO profile VALUES(706062156570820640, 'Archive Test', 500)"
                )
                await source.execute("INSERT INTO allitems VALUES(26)")
                await source.execute("INSERT INTO market VALUES(1, 26)")
                await source.execute(
                    "INSERT INTO profile_god_cleanup_backup_20261203 VALUES(706062156570820640, 'Old God')"
                )
            finally:
                await source.close()

            env = {
                "LEGACY_DATABASE_URL": source_url,
                "BOTTYRPG_DATABASE_URL": DATABASE_URL,
                "LEGACY_SOURCE_LABEL": "integration-test",
            }
            try:
                with patch.dict(os.environ, env, clear=False):
                    dry = await run(apply=False)
                    self.assertEqual(dry["total_rows"], 4)
                    self.assertEqual(dry["mode"], "dry_run")
                    self.assertEqual(
                        await admin.fetchval("SELECT COUNT(*) FROM legacy_import_batches"), 0
                    )

                    first = await run(apply=True)
                    second = await run(apply=True)
                    self.assertEqual(first["archived_rows"], 4)
                    self.assertEqual(first["batch_id"], second["batch_id"])
                    self.assertEqual(
                        await admin.fetchval("SELECT COUNT(*) FROM legacy_import_rows"), 4
                    )
                    self.assertEqual(
                        await admin.fetchval(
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
                    self.assertEqual(
                        await admin.fetchval(
                            """SELECT COUNT(*) FROM legacy_import_rows
                               WHERE source_table = 'profile' AND source_key = '[706062156570820640]'"""
                        ),
                        2,
                    )
            finally:
                await admin.execute(f'DROP DATABASE IF EXISTS "{source_name}" WITH (FORCE)')
                await admin.close()

        asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()
