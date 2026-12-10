import unittest

from scripts.import_legacy import (
    REQUIRED_ARCHIVE_MIGRATIONS,
    TABLE_KEYS,
    canonical_json,
    missing_archive_migrations,
    row_source_key,
    same_database,
)


class LegacyArchiveToolTests(unittest.TestCase):
    def test_source_key_map_matches_audited_primary_keys(self):
        self.assertEqual(
            TABLE_KEYS,
            {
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
            },
        )

    def test_archive_requires_repeat_safe_migrations(self):
        self.assertEqual(
            missing_archive_migrations({"0001_initial.sql", "0002_legacy_domain_schema.sql"}),
            [
                "0003_archive_import_keys.sql",
                "0004_version_legacy_archive_rows.sql",
            ],
        )
        self.assertEqual(missing_archive_migrations(set(REQUIRED_ARCHIVE_MIGRATIONS)), [])

    def test_primary_key_rows_get_stable_keys(self):
        row = {"id": 26, "name": "Dread Howlet"}
        self.assertEqual(row_source_key("allitems", row, 0), "[26]")

    def test_rows_without_primary_key_keep_duplicate_occurrences(self):
        row = {"mother": 1, "father": 2, "name": "Child"}
        first = row_source_key("children", row, 0)
        second = row_source_key("children", row, 1)
        self.assertNotEqual(first, second)
        self.assertEqual(first, row_source_key("children", row, 0))

    def test_json_is_deterministic(self):
        self.assertEqual(canonical_json({"b": 2, "a": 1}), '{"a":1,"b":2}')

    def test_non_finite_float_values_remain_valid_json(self):
        self.assertEqual(canonical_json({"alpha": float("nan")}), '{"alpha":"nan"}')
        self.assertEqual(canonical_json({"alpha": float("inf")}), '{"alpha":"inf"}')

    def test_refuses_same_database_target(self):
        self.assertTrue(
            same_database(
                "postgresql://old:pw@127.0.0.1:5432/idlerpg",
                "postgresql://new:pw@127.0.0.1:5432/idlerpg",
            )
        )
        self.assertFalse(
            same_database(
                "postgresql://old:pw@127.0.0.1:5432/idlerpg",
                "postgresql://new:pw@127.0.0.1:5432/bottyrpg",
            )
        )


if __name__ == "__main__":
    unittest.main()
