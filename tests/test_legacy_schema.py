from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LegacySchemaTests(unittest.TestCase):
    def test_expanded_migration_models_audited_domains(self):
        sql = (ROOT / "migrations" / "0002_legacy_domain_schema.sql").read_text(
            encoding="utf-8"
        )
        expected_tables = [
            "player_legacy_progression", "rpg_guilds", "guild_memberships",
            "rpg_items", "item_market_listings", "item_market_history",
            "hunting_profiles", "hunting_items", "hunting_market_listings",
            "hunting_market_offers", "player_pets", "guild_cities",
            "city_buffs", "city_defenses", "legacy_economy_events",
            "player_loot", "player_bans", "chess_player_ratings",
            "chess_matches", "player_children", "player_coupons",
            "player_reminders", "discord_server_settings", "player_settings",
            "help_requests", "legacy_import_rows",
        ]
        for table in expected_tables:
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", sql)

    def test_marketplace_item_can_exist_outside_inventory(self):
        sql = (ROOT / "migrations" / "0002_legacy_domain_schema.sql").read_text(
            encoding="utf-8"
        )
        self.assertIn("CREATE TABLE IF NOT EXISTS rpg_items", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS item_market_listings", sql)
        self.assertIn(
            "legacy_item_id BIGINT REFERENCES rpg_items(legacy_item_id)", sql
        )
        self.assertIn("legacy_inventory_id BIGINT", sql)
        self.assertNotIn("player_inventory_legacy_item_uidx", sql)
        self.assertIn("legacy_buff_id BIGINT NOT NULL UNIQUE", sql)
        self.assertIn("legacy_defense_id INTEGER NOT NULL UNIQUE", sql)
        self.assertIn("UNIQUE(legacy_item_id, buyer_id)", sql)
        self.assertIn("code VARCHAR(255) NOT NULL UNIQUE", sql)

    def test_transactions_preserve_raw_participants_and_details(self):
        sql = (ROOT / "migrations" / "0002_legacy_domain_schema.sql").read_text(
            encoding="utf-8"
        )
        for field in (
            "from_user_id BIGINT NOT NULL",
            "to_user_id BIGINT NOT NULL",
            "subject VARCHAR(255) NOT NULL",
            "info TEXT NOT NULL",
        ):
            self.assertIn(field, sql)

    def test_lossless_archive_exists(self):
        sql = (ROOT / "migrations" / "0002_legacy_domain_schema.sql").read_text(
            encoding="utf-8"
        )
        self.assertIn("CREATE TABLE IF NOT EXISTS legacy_import_rows", sql)
        self.assertIn("UNIQUE(source_table, source_key)", sql)


if __name__ == "__main__":
    unittest.main()
