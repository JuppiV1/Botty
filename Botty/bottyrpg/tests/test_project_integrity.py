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
        config = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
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


    def test_text_paginator_uses_buttons_not_reactions(self):
        source = (ROOT / "utils" / "paginator.py").read_text(encoding="utf-8")
        text_paginator = source.split("class TextPaginator:", 1)[1].split(
            "class Paginator:", 1
        )[0]
        self.assertIn("class TextPaginatorView(discord.ui.View)", text_paginator)
        for label in ("First", "Previous", "Next", "Last", "Stop"):
            self.assertIn(f'label="{label}"', text_paginator)
        self.assertNotIn("reaction_add", text_paginator)
        self.assertNotIn("add_reaction", text_paginator)

    def test_battle_moves_use_authorized_buttons(self):
        source = (ROOT / "cogs" / "battles" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("class BattleMoveView(discord.ui.View)", source)
        self.assertIn("You are not part of this battle.", source)
        self.assertIn("You have already chosen your move.", source)
        self.assertNotIn('wait_for(\n                        "reaction_add"', source)

    def test_marriage_and_snowball_acceptance_use_confirmation_buttons(self):
        for cog in ("marriage", "snowballfight"):
            source = (ROOT / "cogs" / cog / "__init__.py").read_text(encoding="utf-8")
            self.assertIn("ctx.confirm(", source)
            self.assertNotIn('"reaction_add"', source)
            self.assertNotIn("add_reaction", source)

    def test_weapon_class_damage_bonuses_are_preserved(self):
        source = (ROOT / "classes" / "bot.py").read_text(encoding="utf-8")
        for expected in (
            "type_ == ItemType.Spear and is_paragon",
            "(type_ == ItemType.Dagger or type_ == ItemType.Knife) and is_thief",
            "type_ == ItemType.Sword and is_warrior",
            "type_ == ItemType.Bow and is_ranger",
            "type_ == ItemType.Wand and is_caster",
            "type_ == ItemType.Axe and is_raider",
            "damage += 10",
        ):
            self.assertIn(expected, source)

    def test_credentials_are_placeholders_and_not_shipped_in_env(self):
        config = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["external"]["patreon_token"], "")
        self.assertEqual(config["external"]["okapi_token"], "")
        self.assertEqual(config["external"]["traviapi"], "")
        self.assertEqual(config["statistics"]["topggtoken"], "")
        self.assertEqual(config["statistics"]["dbltoken"], "")
        self.assertEqual(config["statistics"]["bfdtoken"], "")
        self.assertFalse((ROOT.parent / ".env").exists())
        compose = (ROOT.parent / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:", compose)

    def test_god_monster_loader_enforces_stat_and_reward_caps(self):
        source = (ROOT / "utils" / "godmonsters_store.py").read_text(encoding="utf-8")
        for expected in (
            "MAX_MONSTER_HP = 1_000_000",
            "MAX_MONSTER_ATTACK = 100_000",
            "MAX_MONSTER_DEFENSE = 100_000",
            "MAX_REWARD_VALUE = 5_000_000",
            "MAX_REWARD_TYPES = 50",
        ):
            self.assertIn(expected, source)
        self.assertIn("god_key not in seen_gods", source)


    def test_gameplay_cogs_no_longer_use_reaction_interactions(self):
        for path in (ROOT / "cogs").rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            self.assertNotIn("add_reaction(", source, str(path))
            self.assertNotIn('"reaction_add"', source, str(path))
            self.assertNotIn("'reaction_add'", source, str(path))

    def test_trade_and_gambling_decisions_use_participant_buttons(self):
        trade = (ROOT / "cogs" / "transaction" / "__init__.py").read_text(encoding="utf-8")
        gambling = (ROOT / "cogs" / "gambling" / "__init__.py").read_text(encoding="utf-8")
        decision = (ROOT / "utils" / "decision.py").read_text(encoding="utf-8")
        self.assertIn("DecisionView(users, timeout=60)", trade)
        self.assertIn("DecisionView((ctx.author, enemy), timeout=15)", gambling)
        self.assertIn("self.allowed_ids", decision)
        self.assertIn("already made your choice", decision)
        self.assertIn("async def on_timeout", decision)

    def test_god_migration_has_a_scoped_rollback(self):
        rollback = (ROOT / "migrations" / "20261203_rollback_keep_three_gods.sql").read_text(encoding="utf-8")
        self.assertIn("profile_god_cleanup_backup_20261203", rollback)
        self.assertIn('SET "god" = b."god"', rollback)
        self.assertIn('"favor" = b."favor"', rollback)
        self.assertIn('"luck" = b."luck"', rollback)


if __name__ == "__main__":
    unittest.main()
