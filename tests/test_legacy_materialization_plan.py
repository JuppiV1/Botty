import unittest

from scripts.plan_legacy_materialization import build_report


class LegacyMaterializationPlanTests(unittest.TestCase):
    def test_valid_market_listing_without_inventory_is_expected(self):
        rows = [
            {"source_table": "profile", "payload": {"user": 100, "guild": 0}},
            {"source_table": "allitems", "payload": {"id": 26, "owner": 100}},
            {"source_table": "market", "payload": {"id": 1, "item": 26}},
        ]
        report = build_report(4, "a" * 64, rows)
        self.assertTrue(report["ready_for_normalization"])
        self.assertEqual(
            report["expected_special_cases"]["listed_items_without_inventory"],
            1,
        )
        self.assertEqual(report["blocking_reference_issues"], {})
        self.assertFalse(report["writes_performed"])

    def test_missing_inventory_item_blocks_normalization(self):
        rows = [
            {"source_table": "profile", "payload": {"user": 100, "guild": 0}},
            {"source_table": "inventory", "payload": {"id": 9, "item": 999}},
        ]
        report = build_report(5, "b" * 64, rows)
        self.assertFalse(report["ready_for_normalization"])
        self.assertEqual(report["blocking_reference_issues"]["inventory_item_missing"], 1)

    def test_missing_archived_rows_block_normalization(self):
        rows = [
            {"source_table": "profile", "payload": {"user": 100, "guild": 0}},
        ]
        report = build_report(
            8,
            "e" * 64,
            rows,
            {"profile": 1, "allitems": 3},
        )
        self.assertFalse(report["ready_for_normalization"])
        self.assertEqual(
            report["archive_count_mismatches"]["allitems"],
            {"expected": 3, "archived": 0},
        )

    def test_external_transaction_participants_are_non_blocking(self):
        rows = [
            {"source_table": "profile", "payload": {"user": 100, "guild": 0}},
            {
                "source_table": "transactions",
                "payload": {"from": 999, "to": 100},
            },
        ]
        report = build_report(6, "c" * 64, rows)
        self.assertTrue(report["ready_for_normalization"])
        self.assertEqual(
            report["expected_special_cases"]["transactions_with_external_participants"],
            1,
        )

    def test_guild_and_city_relationships_are_checked(self):
        rows = [
            {"source_table": "profile", "payload": {"user": 100, "guild": 8}},
            {"source_table": "guild", "payload": {"id": 8, "leader": 100}},
            {"source_table": "city", "payload": {"name": "Eldoria", "owner": 8}},
            {"source_table": "city_buffs", "payload": {"id": 1, "city": "Missing"}},
        ]
        report = build_report(7, "d" * 64, rows)
        self.assertFalse(report["ready_for_normalization"])
        self.assertEqual(report["blocking_reference_issues"]["city_buff_city_missing"], 1)


if __name__ == "__main__":
    unittest.main()
