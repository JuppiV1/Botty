from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SchemaTests(unittest.TestCase):
    def test_initial_schema_is_separate_from_legacy_database(self):
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        migration = (ROOT / "migrations" / "0001_initial.sql").read_text(encoding="utf-8")
        self.assertIn("bottyrpg", compose)
        self.assertNotIn("idlerpg", compose.lower())
        self.assertIn("CREATE TABLE IF NOT EXISTS players", migration)
        self.assertIn("legacy_payload JSONB", migration)
        self.assertIn("legacy_import_batches", migration)

    def test_no_secrets_are_committed_in_example(self):
        env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("replace_me", env_example)
        self.assertNotIn("DISCORD_BOT_TOKEN=MT", env_example)
        self.assertNotIn("POSTGRES_PASSWORD=owo", env_example)

    def test_no_legacy_code_or_assets_are_bundled(self):
        forbidden = ["idlerpg", "Gelbpunkt", "Diniboy"]
        for path in (ROOT / "bottyrpg").rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            for marker in forbidden:
                self.assertNotIn(marker.lower(), source.lower(), f"{marker} in {path}")


if __name__ == "__main__":
    unittest.main()
