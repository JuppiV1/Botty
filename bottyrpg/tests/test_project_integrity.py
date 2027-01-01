"""Regression tests for BottyRPG configuration and security invariants."""
import json
import pathlib
import re
import tomllib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APPROVED_GODS = {"God of Jupiter", "The Dick Lord", "Botty"}


class ProjectIntegrityTests(unittest.TestCase):
    def test_god_registry_contains_only_approved_gods(self):
        gods = json.loads((ROOT / "gods.json").read_text(encoding="utf-8"))
        self.assertEqual({g["name"] for g in gods}, APPROVED_GODS)

    def test_fallback_config_contains_only_approved_gods(self):
        config = tomllib.loads((ROOT / "config_example.toml").read_text(encoding="utf-8"))
        self.assertEqual({g["name"] for g in config["gods"]}, APPROVED_GODS)

    def test_god_monsters_are_attached_to_approved_gods(self):
        monsters = json.loads((ROOT / "godmonsters.json").read_text(encoding="utf-8"))
        self.assertTrue({m["god"] for m in monsters}.issubset(APPROVED_GODS))

    def test_crate_emojis_use_current_server_ids(self):
        source = (ROOT / "cogs" / "crates" / "__init__.py").read_text(encoding="utf-8")
        for emoji_id in (
            "1577719314990239754", "1577719372456141013",
            "1577719421433151498", "1577719495789776951",
            "1577719546251452528", "1577719601964253256",
        ):
            self.assertIn(emoji_id, source)
        self.assertNotIn("896715561520750632", source)

    def test_epic_is_an_alias_for_legacy_magic_crate_key(self):
        source = (ROOT / "classes" / "converters.py").read_text(encoding="utf-8")
        self.assertIn('"epic": "magic"', source)
        self.assertIn('"e": "magic"', source)

    def test_command_entrypoint_enables_case_insensitive_matching(self):
        source = (ROOT.parent / "discord_botty.py").read_text(encoding="utf-8")
        self.assertIn('kwargs.setdefault("case_insensitive", True)', source)
        self.assertIn("_set_command_tree_case_insensitive(self)", source)

    def test_global_bot_controls_are_owner_only(self):
        source = (ROOT.parent / "discord_botty.py").read_text(encoding="utf-8")
        for function in ("mode_command", "reset_memory", "thinking_command", "ai_command", "shutdown"):
            match = re.search(r"@commands\.is_owner\(\)\s+async def " + function, source)
            self.assertIsNotNone(match, function)

    def test_mentions_are_disabled_by_default(self):
        source = (ROOT.parent / "discord_botty.py").read_text(encoding="utf-8")
        self.assertIn('kwargs.setdefault("allowed_mentions", discord.AllowedMentions.none())', source)

    def test_hunting_cooldown_is_committed_after_the_hunt(self):
        source = (ROOT / "cogs" / "hunting" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("await self._run_hunt(ctx)", source)
        self.assertIn("await self._finish_cooldown(ctx, completed)", source)
        self.assertIn('"SET", lock_key, "1", "EX", 3600, "NX"', source)

    def test_marketplace_locks_profiles_in_sorted_order_and_charges_fee(self):
        source = (ROOT / "cogs" / "hunting" / "__init__.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(source.count('profile_ids = sorted((ctx.author.id,'), 2)
        self.assertIn("MARKET_FEE_RATE = 0.05", source)

    def test_god_cleanup_migration_preserves_affected_god_fields(self):
        migration = (ROOT / "migrations" / "20261203_keep_three_gods.sql").read_text(encoding="utf-8")
        self.assertIn("profile_god_cleanup_backup_20261203", migration)
        self.assertIn('"favor" = 0', migration)
        self.assertIn('"luck" = 1.0', migration)

    def test_god_monster_subcommands_have_explicit_god_checks(self):
        source = (ROOT / "cogs" / "hunting" / "__init__.py").read_text(encoding="utf-8")
        for function in (
            "godmonster_create", "godmonster_edit", "godmonster_reward",
            "godmonster_reward_add", "godmonster_reward_remove",
            "godmonster_enable", "godmonster_disable",
        ):
            match = re.search(r"@is_god\(\)\s+async def " + function, source)
            self.assertIsNotNone(match, function)


if __name__ == "__main__":
    unittest.main()
