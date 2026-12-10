import unittest

from bottyrpg.core.config import ConfigurationError, Settings


class SettingsTests(unittest.TestCase):
    def base_env(self):
        return {"DISCORD_BOT_TOKEN": "test-token", "POSTGRES_PASSWORD": "test-password"}

    def test_loads_safe_defaults(self):
        settings = Settings.from_env(self.base_env())
        self.assertEqual(settings.postgres_db, "bottyrpg")
        self.assertEqual(settings.postgres_user, "bottyrpg")
        self.assertEqual(settings.owner_ids, frozenset())
        self.assertIn("bottyrpg", settings.postgres_dsn)

    def test_owner_ids_are_parsed(self):
        env = self.base_env()
        env["BOT_OWNER_IDS"] = "123, 456"
        self.assertEqual(Settings.from_env(env).owner_ids, frozenset({123, 456}))

    def test_missing_token_is_rejected(self):
        env = {"POSTGRES_PASSWORD": "secret"}
        with self.assertRaises(ConfigurationError):
            Settings.from_env(env)

    def test_migrations_do_not_require_a_discord_token(self):
        settings = Settings.from_env(
            {"POSTGRES_PASSWORD": "migration-password"},
            require_discord_token=False,
        )
        self.assertEqual(settings.discord_bot_token, "")
        self.assertEqual(settings.postgres_db, "bottyrpg")

    def test_missing_database_password_is_rejected(self):
        env = {"DISCORD_BOT_TOKEN": "token"}
        with self.assertRaises(ConfigurationError):
            Settings.from_env(env)

    def test_placeholder_database_password_is_rejected(self):
        env = self.base_env()
        env["POSTGRES_PASSWORD"] = "replace_with_a_long_random_password"
        with self.assertRaises(ConfigurationError):
            Settings.from_env(env)

    def test_invalid_owner_id_is_rejected(self):
        env = self.base_env()
        env["BOT_OWNER_IDS"] = "abc"
        with self.assertRaises(ConfigurationError):
            Settings.from_env(env)

    def test_password_is_url_encoded_in_dsn(self):
        env = self.base_env()
        env["POSTGRES_PASSWORD"] = "a/b:c@d"
        self.assertIn("a%2Fb%3Ac%40d", Settings.from_env(env).postgres_dsn)


if __name__ == "__main__":
    unittest.main()
