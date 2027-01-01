from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MigrationRunnerTests(unittest.TestCase):
    def test_migrations_are_numbered_and_sorted(self):
        migrations = sorted((ROOT / "migrations").glob("*.sql"))
        self.assertTrue(migrations)
        self.assertTrue(all(path.name[:4].isdigit() for path in migrations))

    def test_initial_migration_has_constraints_and_indexes(self):
        sql = (ROOT / "migrations" / "0001_initial.sql").read_text(encoding="utf-8")
        self.assertIn("CHECK (coins >= 0)", sql)
        self.assertIn("REFERENCES players", sql)
        self.assertIn("CREATE INDEX", sql)
        self.assertIn("UNIQUE", sql)


if __name__ == "__main__":
    unittest.main()
