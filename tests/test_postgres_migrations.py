"""PostgreSQL integration coverage for the real migration runner.

The test is skipped locally unless BOTTYRPG_TEST_DATABASE_URL is set. CI supplies
an ephemeral PostgreSQL service, so production or legacy databases are never used.
"""

import asyncio
import os
import unittest

import asyncpg

from bottyrpg.core.config import Settings
from bottyrpg.db.migrations import apply_migrations


DATABASE_URL = os.environ.get("BOTTYRPG_TEST_DATABASE_URL")


@unittest.skipUnless(DATABASE_URL, "requires disposable PostgreSQL test database")
class PostgreSQLMigrationTests(unittest.TestCase):
    def test_migrations_apply_twice_and_preserve_legacy_relationships(self):
        async def exercise():
            settings = Settings(
                discord_bot_token="test-token",
                owner_ids=frozenset(),
                postgres_host="127.0.0.1",
                postgres_port=5432,
                postgres_db="bottyrpg_test",
                postgres_user="bottyrpg",
                postgres_password="test-password",
                redis_url="redis://127.0.0.1:6379/0",
                source_url="https://example.invalid",
                log_level="INFO",
                ollama_base_url="http://127.0.0.1:11434",
                ollama_model="",
            )
            first = await apply_migrations(settings)
            second = await apply_migrations(settings)
            self.assertEqual(
                first,
                [
                    "0001_initial.sql",
                    "0002_legacy_domain_schema.sql",
                    "0003_archive_import_keys.sql",
                    "0004_version_legacy_archive_rows.sql",
                    "0005_legacy_coupon_key.sql",
                    "0006_materialization_runs.sql",
                ],
            )
            self.assertEqual(second, [])

            connection = await asyncpg.connect(DATABASE_URL)
            try:
                self.assertTrue(
                    await connection.fetchval(
                        "SELECT to_regclass('public.legacy_materialization_runs') IS NOT NULL"
                    )
                )
                await connection.execute(
                    "INSERT INTO players(discord_user_id, display_name, coins) VALUES($1, $2, $3)",
                    706062156570820640,
                    "Migration Test",
                    1000,
                )
                await connection.execute(
                    """INSERT INTO rpg_guilds(legacy_guild_id, name, member_limit, leader_user_id)
                       VALUES(1, 'Test Guild', 10, $1)""",
                    706062156570820640,
                )
                await connection.execute(
                    """INSERT INTO guild_memberships(player_id, guild_id)
                       SELECT $1, id FROM rpg_guilds WHERE legacy_guild_id = 1""",
                    706062156570820640,
                )
                # The listed item intentionally has no player_inventory row.
                await connection.execute(
                    """INSERT INTO rpg_items
                       (legacy_item_id, owner_id, name, value, item_type, damage, armor, hand)
                       VALUES(26, $1, 'Dread Howlet of Dusk', 232, 'Howlet', 88, 0, 'right')""",
                    706062156570820640,
                )
                await connection.execute(
                    """INSERT INTO item_market_listings
                       (legacy_listing_id, legacy_item_id, seller_id, price)
                       VALUES(1, 26, $1, 400)""",
                    706062156570820640,
                )
                await connection.execute(
                    """INSERT INTO legacy_economy_events
                       (legacy_transaction_id, from_user_id, to_user_id, subject, info, occurred_at)
                       VALUES(1, 999999999999999999, $1, 'system transfer', 'raw legacy event', NOW())""",
                    706062156570820640,
                )
                listing = await connection.fetchrow(
                    """SELECT l.price, i.name,
                              EXISTS(SELECT 1 FROM player_inventory pi
                                     WHERE pi.legacy_item_id = i.legacy_item_id) AS in_inventory
                       FROM item_market_listings l
                       JOIN rpg_items i ON i.legacy_item_id = l.legacy_item_id
                       WHERE l.legacy_listing_id = 1"""
                )
                self.assertEqual(listing["price"], 400)
                self.assertEqual(listing["name"], "Dread Howlet of Dusk")
                self.assertFalse(listing["in_inventory"])
                event = await connection.fetchrow(
                    "SELECT from_user_id, info FROM legacy_economy_events WHERE legacy_transaction_id = 1"
                )
                self.assertEqual(event["from_user_id"], 999999999999999999)
                self.assertEqual(event["info"], "raw legacy event")
                self.assertEqual(
                    await connection.fetchval("SELECT COUNT(*) FROM guild_memberships"), 1
                )

                # Legacy coupon.code is the primary key; coupon.id is not unique.
                await connection.execute(
                    """INSERT INTO player_coupons
                       (legacy_coupon_id, from_user_id, to_user_id, code)
                       VALUES(7, $1, NULL, 'COUPON-A')""",
                    706062156570820640,
                )
                await connection.execute(
                    """INSERT INTO player_coupons
                       (legacy_coupon_id, from_user_id, to_user_id, code)
                       VALUES(7, $1, NULL, 'COUPON-B')""",
                    706062156570820640,
                )
                self.assertEqual(
                    await connection.fetchval(
                        "SELECT COUNT(*) FROM player_coupons WHERE legacy_coupon_id = 7"
                    ),
                    2,
                )

                # Preserve nullable legacy ownership and listings with a missing item.
                await connection.execute(
                    """INSERT INTO rpg_items
                       (legacy_item_id, owner_id, name, value, item_type, damage, armor, hand)
                       VALUES(27, NULL, 'Unowned legacy item', 1, 'Material', 0, 0, 'none')"""
                )
                await connection.execute(
                    """INSERT INTO player_inventory
                       (owner_id, item_key, legacy_inventory_id, legacy_item_id, equipped)
                       VALUES(NULL, 'legacy-item:27', 999, 27, FALSE)"""
                )
                await connection.execute(
                    """INSERT INTO item_market_listings
                       (legacy_listing_id, legacy_item_id, seller_id, price)
                       VALUES(2, NULL, NULL, 1)"""
                )
                self.assertEqual(
                    await connection.fetchval(
                        "SELECT COUNT(*) FROM item_market_listings WHERE legacy_item_id IS NULL"
                    ),
                    1,
                )
                self.assertEqual(
                    await connection.fetchval(
                        "SELECT owner_id FROM player_inventory WHERE legacy_inventory_id = 999"
                    ),
                    None,
                )
                # Legacy inventory.item has no UNIQUE constraint.
                await connection.execute(
                    """INSERT INTO player_inventory
                       (owner_id, item_key, legacy_inventory_id, legacy_item_id, equipped)
                       VALUES(NULL, 'legacy-inventory:1000', 1000, 27, FALSE)"""
                )
                self.assertEqual(
                    await connection.fetchval(
                        "SELECT COUNT(*) FROM player_inventory WHERE legacy_item_id = 27"
                    ),
                    2,
                )

                # The source schema allows only one active hunt listing per item and
                # one offer per item/buyer. Keep those rules in the destination.
                await connection.execute(
                    """INSERT INTO hunting_items
                       (legacy_item_id, owner_id, name, rarity, item_type, value, source_monster)
                       VALUES(3, $1, 'Test material', 'common', 'material', 1, 'Test monster')""",
                    706062156570820640,
                )
                await connection.execute(
                    """INSERT INTO hunting_market_listings
                       (legacy_listing_id, legacy_item_id, seller_id, price)
                       VALUES(1, 3, $1, 100)""",
                    706062156570820640,
                )
                with self.assertRaises(asyncpg.UniqueViolationError):
                    async with connection.transaction():
                        await connection.execute(
                            """INSERT INTO hunting_market_listings
                               (legacy_listing_id, legacy_item_id, seller_id, price)
                               VALUES(2, 3, $1, 200)""",
                            706062156570820640,
                        )
                # Multiple legacy inventory rows may reference the same item and owner.
                await connection.execute(
                    """INSERT INTO rpg_items
                       (legacy_item_id, owner_id, name, value, item_type, damage, armor, hand)
                       VALUES(28, $1, 'Duplicate-link test item', 1, 'Test', 0, 0, 'none')""",
                    706062156570820640,
                )
                await connection.execute(
                    """INSERT INTO player_inventory
                       (owner_id, item_key, legacy_inventory_id, legacy_item_id, equipped)
                       VALUES($1, 'legacy-inventory:1001', 1001, 28, FALSE),
                             ($1, 'legacy-inventory:1002', 1002, 28, TRUE)""",
                    706062156570820640,
                )
                self.assertEqual(
                    await connection.fetchval(
                        "SELECT COUNT(*) FROM player_inventory WHERE legacy_item_id = 28"
                    ),
                    2,
                )

                await connection.execute(
                    "INSERT INTO players(discord_user_id, display_name) VALUES($1, $2)",
                    800000000000000001,
                    "Offer Buyer",
                )
                await connection.execute(
                    """INSERT INTO hunting_market_offers
                       (legacy_offer_id, legacy_item_id, seller_id, buyer_id, price)
                       VALUES(1, 3, $1, $2, 50)""",
                    706062156570820640,
                    800000000000000001,
                )
                with self.assertRaises(asyncpg.UniqueViolationError):
                    async with connection.transaction():
                        await connection.execute(
                            """INSERT INTO hunting_market_offers
                               (legacy_offer_id, legacy_item_id, seller_id, buyer_id, price)
                               VALUES(2, 3, $1, $2, 60)""",
                            706062156570820640,
                            800000000000000001,
                        )
            finally:
                await connection.close()

        asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()
