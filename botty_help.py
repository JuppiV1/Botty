"""
Categorized help for public Botty + BottyRPG commands, with a separate owner-only help command.

    <prefix>help                 -> public command categories and menus
    <prefix>help <category>      -> list commands in a category
    <prefix>help <command>       -> detailed help for one public command
    <prefix>ownerhelp            -> private owner controls and owner-only RPG tools
    (slash form: /help topic:<category or command>)

The public help never lists owner-only commands. The owner help command is prefix-only
and restricted to the configured bot owner.
"""
from __future__ import annotations

import difflib
import math
import os
from functools import lru_cache
from typing import Callable, Optional

import discord
from discord import app_commands
from discord.ext import commands

# ── Static description of Botty's own (non-BottyRPG) commands ──────────────────
# command name -> short description (used as a fallback if the command has none)
BOTTY_SECTIONS: dict[str, dict] = {
    "chat": {
        "label": "Botty – Chat",
        "emoji": "💬",
        "description": "Talk to the AI. Mention me, or turn on continuous chat.",
        "commands": ["con", "coff", "roast", "status", "about", "help"],
    },
    "moderation": {
        "label": "Botty – Server Moderation",
        "emoji": "🧹",
        "description": "Server moderation tools for administrators.",
        "commands": ["clean"],
    },
    "utility": {
        "label": "Botty – Cooldowns",
        "emoji": "⏳",
        "description": "Check your active personal cooldowns.",
        "commands": ["cd"],
    },
    "trials": {
        "label": "Botty – Community Trials",
        "emoji": "⚔️",
        "description": "Join cooperative boss battles, earn Trial medals, and spend them in the Trial shop.",
        "commands": ["trial", "trialspawn", "trials", "trialjoin", "trialmembers", "trialstart", "trialattack", "trialstatus", "trialstamina", "trialpublic", "trialprivate", "trialkick", "trialmedals", "trialshop", "trialbuy"],
    },
}

# Commands restricted to the configured bot owner. These never appear in normal help.
OWNER_BOTTY_SECTIONS: dict[str, dict] = {
    "owner": {
        "label": "Botty – Owner Controls",
        "emoji": "🔒",
        "description": "Private Botty controls. Only the configured bot owner can use these.",
        "commands": ["ai", "mode", "thinking", "reset", "tokens", "hotfix",
                     "shutdown", "resetcd", "ownerhelp"],
    },
}

# Curated BottyRPG sections.  Names are looked up on the live bot at render time, so a command that
# was removed/renamed simply drops out of its section instead of showing a dead entry.
RPG_SECTIONS: dict[str, dict] = {
    "rpg-start": {
        "label": "BottyRPG – Getting Started",
        "emoji": "🗡️",
        "description": "Make a character and start playing.",
        "commands": ["create", "rpgprofile", "adventure", "adventures", "activeadventure",
                     "adventurestatus", "crates", "open", "daily", "inventory", "equip", "tutorial"],
    },
    "rpg-character": {
        "label": "BottyRPG – Character & Gear",
        "emoji": "🧙",
        "description": "Profile, classes, races, choosing a God, praying, Favor and follower rankings.",
        "commands": ["rpgprofile", "profile2", "xp", "luck", "inventory", "items", "equip", "unequip",
                     "merge", "upgradeweapon", "class", "myclass", "evolve", "tree", "race", "pet",
                     "steal", "gods", "follow", "unfollow", "pray", "favor", "followers", "sacrifice",
                     "rename", "colour", "claimbadges", "delete"],
    },
    "rpg-hunting": {
        "label": "BottyRPG – Hunting",
        "emoji": "🏹",
        "description": "Random monster encounters, boss battles, Hunting rewards and player trading.",
        "commands": ["hunt", "hunt monsters", "hunt status", "hunt inventory", "hunt market",
                     "hunt sell", "hunt unlist", "hunt buy", "hunt offer", "hunt accept", "hunt decline", "hunt canceloffer"],
    },
    "rpg-god-monsters": {
        "label": "BottyRPG – God Monsters",
        "emoji": "🌟",
        "description": "Player-Gods manage their own God's unique Hunting monster and tradable rewards. Monster ownership follows the God, not the appointed player.",
        "commands": ["godmonster", "godmonster create", "godmonster edit", "godmonster reward",
                     "godmonster reward add", "godmonster reward remove", "godmonster enable",
                     "godmonster disable", "godspawn"],
    },
    "rpg-adventure": {
        "label": "BottyRPG – Adventure & Loot",
        "emoji": "🗺️",
        "description": "Quests, crates and daily rewards.",
        "commands": ["adventure", "adventures", "adventurestatus", "activeadventure", "cancel",
                     "deaths", "crates", "open", "daily", "streak", "adventureremind"],
    },
    "rpg-economy": {
        "label": "BottyRPG – Economy & Trading",
        "emoji": "💰",
        "description": "Shops, trades, boosters and the money game.",
        "commands": ["economy", "give", "exchange", "shop", "buy", "sell", "masssell", "sellall",
                     "remove", "offer", "pending", "shophistory", "trade", "tradecrate", "offercrate",
                     "merchant", "merchall", "trader", "store", "purchase", "boosters", "activate",
                     "richest"],
    },
    "rpg-social": {
        "label": "BottyRPG – Guilds & Family",
        "emoji": "🏰",
        "description": "Guilds, alliances, marriage and children.",
        "commands": ["guild", "guild create", "guild info", "guild members", "guild ladder",
                     "guild channel", "guild adventure", "guild adventurestatus",
                     "alliance", "alliance build", "alliance build building", "alliance build defense",
                     "alliance demolish", "alliance buildings", "alliance defenses", "alliance occupy",
                     "alliance attack", "alliance timers", "cities",
                     "propose", "divorce", "relationship", "lovescore", "spoil", "date",
                     "child", "family", "familyevent", "lovers"],
    },
    "rpg-fun": {
        "label": "BottyRPG – Battles & Games",
        "emoji": "⚔️",
        "description": "PvP, raids, tournaments and gambling.",
        "commands": ["battle", "raidbattle", "activebattle", "pvpstats", "highscore", "raid",
                     "raidstats", "increase", "tournament", "raidtournament", "hungergames",
                     "flip", "bet", "blackjack", "roulette", "draw", "dos"],
    },
    "rpg-utility": {
        "label": "BottyRPG – Utility & Info",
        "emoji": "🧰",
        "description": "Reminders, cooldowns, language, avatar tools, bot info and links.",
        "commands": ["prefix", "language", "avatar", "remind", "reminders", "timers", "cdlist", "clusters",
                     "calc", "stats", "uptime", "talk", "wikipedia", "idlewiki", "web", "source",
                     "invite", "support", "rules", "partners", "vote", "imgur", "pixelfy", "edgy",
                     "invert", "oil", "helpme", "documentation"],
    },
    "rpg-perks": {
        "label": "BottyRPG – Supporter Perks",
        "emoji": "💎",
        "description": "Patreon/donator extras: backgrounds, item names, daily boosters.",
        "commands": ["patreon", "background", "makebackground", "eventbackground", "eventbackgrounds",
                     "weaponname", "weapontype", "resetitem", "donatordaily", "updateguild"],
    },
    # Filled in automatically at render time with every visible BottyRPG command that is not listed in a
    # curated section above -- so new/renamed commands still show up in the help without editing this file.
    "rpg-other": {
        "label": "BottyRPG – More Commands",
        "emoji": "📦",
        "description": "Everything else not listed in the categories above.",
        "dynamic": True,
        "commands": [],
    },
    "rpg-gm": {
        "label": "BottyRPG – Game Master Tools",
        "emoji": "🛡️",
        "description": "Every visible Game Master command, including nested city, God, moderation, economy and event tools.",
        "game_master_only": True,
        "dynamic_gm": True,
        "commands": [],
    },
    "rpg-owner": {
        "label": "BottyRPG – Owner Utilities",
        "emoji": "🔐",
        "description": "Private internal owner commands.",
        "owner_only": True,
        "dynamic_owner": True,
        "commands": [],
    },
    "rpg-admin": {
        "label": "BottyRPG – Admin (owner only)",
        "emoji": "🛠️",
        "description": "All owner-only BottyRPG game-management commands.",
        "owner_only": True,
        "dynamic_rpg_admin": True,
        "commands": [],
    },
}

BOTTYRPG_HUB_KEY = "bottyrpg"
HOME_KEY = "home"
PER_PAGE = 8
MAX_LINE = 220
MENU_TIMEOUT = 180.0
COLOR = discord.Color.blurple()


def _trim(text: str, limit: int = MAX_LINE) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _gettext(text: Optional[str]) -> str:
    """Translate BottyRPG strings if the i18n helper is available."""
    if not text:
        return ""
    try:
        from bottyrpg.utils.i18n import _

        return _(text)
    except Exception:
        return text


def _add_lines_field(embed: discord.Embed, name: str, lines: list[str], limit: int = 1000) -> None:
    """Add `lines` to the embed, splitting over several fields (an embed field holds 1024 chars)."""
    chunk: list[str] = []
    size = 0
    first = True
    for line in lines + [None]:  # type: ignore[list-item]
        if line is None or size + len(line) + 1 > limit:
            if chunk:
                embed.add_field(name=name if first else "\u200b", value="\n".join(chunk), inline=False)
                first, chunk, size = False, [], 0
        if line is not None:
            chunk.append(line)
            size += len(line) + 1


_COMMAND_WORDS = tuple(sorted({
    "active", "adventure", "admin", "all", "abandon", "accept", "add", "avatar",
    "background", "badges", "ban", "battle", "bet", "blackjack", "buy", "cancel",
    "char", "character", "children", "claim", "clear", "class", "coff", "colour",
    "create", "crate", "crates", "daily", "date", "decline", "delete", "defense",
    "documentation", "donator", "draw", "edgy", "equip", "event", "exchange",
    "family", "favor", "follow", "games", "give", "god", "guild", "help", "high",
    "history", "hunger", "idle", "image", "increase", "info", "inventory", "invite",
    "item", "items", "join", "kick", "ladder", "language", "level", "list", "love",
    "luck", "make", "marriage", "mass", "math", "members", "medals", "me", "merge",
    "monster", "money", "name", "offer", "open", "oil", "partners", "pending",
    "pet", "pixelfy", "player", "pray", "profile", "public", "private", "purchase",
    "pvp", "quest", "raid", "race", "remind", "remove", "rename", "reset", "reward",
    "richest", "rpg", "roulette", "sell", "score", "server", "set", "shop",
    "spawn", "spawns", "stats", "status", "stamina", "start", "steal", "streak",
    "support", "talk", "time", "timers", "token", "tokens", "trade", "trader",
    "trading", "trades", "trial", "tournament", "type", "unfollow", "unmake",
    "unlist", "upgrade", "weapon", "wikipedia", "wiki", "web", "xp", "alliance",
    "backgrounds", "events", "godless", "history",
    "monster", "remind", "reminder", "reminders", "stats", "toggle", "top",
    "adventures", "trials", "followers", "boosters", "spawns", "games", "children",
    "badges", "offers", "commands", "aliases", "database", "cooldown", "cooldowns",
    "ai", "botty", "gm", "owner", "cd", "cache",
}, key=lambda word: (-len(word), word)))


@lru_cache(maxsize=512)
def _split_command_words(name: str) -> tuple[str, ...] | None:
    """Split concatenated command names using known Botty/RPG command vocabulary."""
    @lru_cache(maxsize=None)
    def solve(position: int):
        if position == len(name):
            return ()
        candidates = []
        for word in _COMMAND_WORDS:
            if name.startswith(word, position):
                tail = solve(position + len(word))
                if tail is not None:
                    candidates.append((word, *tail))
        if not candidates:
            return None
        return min(candidates, key=lambda parts: (len(parts), tuple(-len(part) for part in parts)))

    result = solve(0)
    return result if result and len(result) > 1 else None


def resolve_prefix(bot: commands.Bot) -> str:
    """The live command prefix (the one set by BOT_PREFIX in discord_botty.py).

    Everything in the help that looks like a prefix goes through this, so changing BOT_PREFIX
    changes the whole help -- no hardcoded '%', '$', '`' or '/' left.
    """
    pfx = getattr(bot, "command_prefix", None)
    if isinstance(pfx, str) and pfx:
        return pfx
    if isinstance(pfx, (list, tuple)) and pfx and isinstance(pfx[0], str):
        return pfx[0]
    cfg = getattr(getattr(bot, "config", None), "bot", None)
    gp = getattr(cfg, "global_prefix", None)
    if isinstance(gp, str) and gp:
        return gp
    return os.getenv("BOT_PREFIX", "b")


class HelpContext:
    """Everything the embed builders need, resolved once per invocation."""

    def __init__(self, ctx: commands.Context, status_fn: Optional[Callable[[], dict]], owner_mode: bool = False):
        self.ctx = ctx
        self.bot: commands.Bot = ctx.bot
        self.author = ctx.author
        self.status = (status_fn() if status_fn else {}) or {}
        self.prefix = resolve_prefix(self.bot)
        self.owner_mode = owner_mode

    # --- permissions -------------------------------------------------------
    @property
    def is_owner(self) -> bool:
        owner_id = getattr(self.bot, "owner_id", None)
        owner_ids = getattr(self.bot, "owner_ids", None) or set()
        return self.author.id == owner_id or self.author.id in owner_ids

    @property
    def is_game_master(self) -> bool:
        cfg = getattr(self.bot, "config", None)
        masters = getattr(getattr(cfg, "game", None), "game_masters", []) or []
        return self.author.id in masters

    # --- BottyRPG discovery -------------------------------------------------
    @property
    def bottyrpg_on(self) -> bool:
        return bool(getattr(self.bot, "bottyrpg_ready", False))

    @property
    def bottyrpg_colour(self) -> int:
        try:
            return int(self.bot.config.game.primary_colour)
        except Exception:
            return 16759808

    def can_see_cog(self, cog: commands.Cog) -> bool:
        name = cog.qualified_name
        if name == "GameMaster":
            return self.is_game_master or (self.is_owner and self.owner_mode)
        if name in ("Owner", "RPGAdmin"):
            return self.is_owner and self.owner_mode
        return True

    @property
    def botty_sections(self) -> dict[str, dict]:
        sections = dict(BOTTY_SECTIONS)
        if self.is_owner and self.owner_mode:
            sections.update(OWNER_BOTTY_SECTIONS)
        return sections

    def bottyrpg_cogs(self) -> list[commands.Cog]:
        if not self.bottyrpg_on:
            return []
        out = []
        for cog in self.bot.cogs.values():
            if not type(cog).__module__.startswith("bottyrpg.cogs."):
                continue
            if not self.can_see_cog(cog):
                continue
            visible = [c for c in cog.get_commands() if not c.hidden]
            if not visible and cog.qualified_name != "GameMaster":
                if not (self.owner_mode and self.is_owner and cog.qualified_name in ("Owner", "RPGAdmin")):
                    continue
            out.append(cog)
        return sorted(out, key=lambda c: c.qualified_name.lower())

    def find_cog(self, name: str) -> Optional[commands.Cog]:
        name = name.lower().replace(" ", "")
        for cog in self.bottyrpg_cogs():
            if cog.qualified_name.lower() == name:
                return cog
        return None

    def is_bottyrpg_command(self, cmd: commands.Command) -> bool:
        return bool(cmd.cog) and type(cmd.cog).__module__.startswith("bottyrpg.cogs.")

    # --- command formatting -------------------------------------------------
    @staticmethod
    def readable_command_name(cmd: commands.Command) -> str:
        """Human-readable names for flat commands whose words were historically concatenated."""
        names = {
            "rpgprofile": "profile",
            "trialspawn": "trial spawn",
            "trialjoin": "trial join",
            "trialmembers": "trial members",
            "trialstart": "trial start",
            "trialattack": "trial attack",
            "trialstatus": "trial status",
            "trialstamina": "trial stamina",
            "trialpublic": "trial pub",
            "trialprivate": "trial priv",
            "trialkick": "trial kick",
            "trialmedals": "trial medals",
            "trialshop": "trial shop",
            "trialbuy": "trial buy",
        }
        if readable := names.get(cmd.qualified_name):
            return readable
        if " " in cmd.qualified_name:
            return cmd.qualified_name
        callback_name = getattr(getattr(cmd, "callback", None), "__name__", "")
        parts = [part for part in callback_name.casefold().split("_") if part]
        compact_name = cmd.qualified_name.casefold()
        for start in range(len(parts)):
            suffix = parts[start:]
            if len(suffix) > 1 and "".join(suffix) == compact_name:
                return " ".join(suffix)
        words = _split_command_words(compact_name)
        return " ".join(words) if words else cmd.qualified_name

    def botty_commands(self, section: str) -> list[commands.Command]:
        if section == "owner":
            # Discover every owner-gated host command dynamically so new controls
            # automatically appear in owner help and never leak into public help.
            out = [
                cmd for cmd in self.bot.walk_commands()
                if self.is_owner_command(cmd) and not self.is_bottyrpg_command(cmd)
            ]
            return sorted(
                {cmd.qualified_name: cmd for cmd in out}.values(),
                key=lambda cmd: (cmd.qualified_name.count(" "), cmd.qualified_name.lower()),
            )
        out = []
        for name in self.botty_sections[section]["commands"]:
            cmd = self.bot.get_command(name)
            if cmd is not None:
                out.append(cmd)
        return out

    def rpg_sections(self) -> dict[str, dict]:
        """Curated BottyRPG sections this user may see (none if the RPG module is offline)."""
        if not self.bottyrpg_on:
            return {}
        out = {}
        for k, v in RPG_SECTIONS.items():
            if v.get("owner_only") and not (self.is_owner and self.owner_mode):
                continue
            if v.get("game_master_only") and not (self.is_game_master or (self.is_owner and self.owner_mode)):
                continue
            if v.get("dynamic") and not self.rpg_other_commands():
                continue
            if v.get("dynamic_owner") and not self.rpg_owner_commands():
                continue
            if v.get("dynamic_rpg_admin") and not self.rpg_admin_commands():
                continue
            out[k] = v
        return out

    @staticmethod
    def _visible_tree(cog: commands.Cog) -> list[commands.Command]:
        """Return every visible command, including nested group subcommands."""
        return sorted(
            (cmd for cmd in cog.walk_commands() if not cmd.hidden),
            key=lambda cmd: (cmd.qualified_name.count(" "), cmd.qualified_name.lower()),
        )

    def _all_rpg_commands(self) -> list[commands.Command]:
        out: list[commands.Command] = []
        seen: set[str] = set()
        for cog in self.bottyrpg_cogs():
            for cmd in self._visible_tree(cog):
                if cmd.qualified_name not in seen:
                    seen.add(cmd.qualified_name)
                    out.append(cmd)
        return out

    @staticmethod
    def _has_owner_check(cmd: commands.Command) -> bool:
        """Detect owner checks on a command or any parent group."""
        current = cmd
        while current is not None:
            for check in getattr(current, "checks", ()):
                name = getattr(check, "__qualname__", "") or getattr(check, "__name__", "")
                lowered = name.lower()
                if "is_owner.<locals>" in lowered or "is_rpg_admin" in lowered:
                    return True
            current = getattr(current, "parent", None)
        return bool(cmd.cog and cmd.cog.qualified_name in ("Owner", "RPGAdmin", "Jishaku"))

    def is_owner_command(self, cmd: commands.Command) -> bool:
        """Owner cog commands and commands with explicit owner checks are private."""
        return self._has_owner_check(cmd) or bool(
            cmd.cog and cmd.cog.qualified_name in ("Owner", "RPGAdmin", "Jishaku")
        )

    @staticmethod
    def _has_gm_check(cmd: commands.Command) -> bool:
        """Detect Game Master checks on a command or one of its parent groups."""
        current = cmd
        while current is not None:
            for check in getattr(current, "checks", ()):
                name = getattr(check, "__qualname__", "") or getattr(check, "__name__", "")
                if "is_gm" in name.lower():
                    return True
            current = getattr(current, "parent", None)
        return False

    def rpg_gm_commands(self) -> list[commands.Command]:
        """Discover all GM-gated commands across every BottyRPG cog, including hidden ones."""
        found: dict[str, commands.Command] = {}
        for cog in self.bot.cogs.values():
            if not type(cog).__module__.startswith("bottyrpg.cogs."):
                continue
            if not self.can_see_cog(cog):
                continue
            # Inspect every RPG cog, including cogs whose GM commands are all hidden.
            for cmd in cog.walk_commands():
                if self._has_gm_check(cmd):
                    found[cmd.qualified_name] = cmd
        return sorted(found.values(), key=lambda cmd: (cmd.qualified_name.count(" "), cmd.qualified_name.lower()))

    def rpg_admin_commands(self) -> list[commands.Command]:
        """Discover every owner-only RPGAdmin command, including nested subcommands."""
        if not (self.is_owner and self.owner_mode):
            return []
        cog = self.bot.get_cog("RPGAdmin")
        if cog is None:
            return []
        return sorted(
            cog.walk_commands(),
            key=lambda cmd: (cmd.qualified_name.count(" "), cmd.qualified_name.lower()),
        )

    def rpg_owner_commands(self) -> list[commands.Command]:
        """All owner-cog commands, including intentionally hidden internal commands."""
        if not (self.is_owner and self.owner_mode):
            return []
        found: dict[str, commands.Command] = {}
        cog = self.bot.get_cog("Owner")
        if cog is not None:
            for cmd in cog.walk_commands():
                found[cmd.qualified_name] = cmd
        return sorted(
            found.values(),
            key=lambda cmd: (cmd.qualified_name.count(" "), cmd.qualified_name.lower()),
        )

    def rpg_other_commands(self) -> list[commands.Command]:
        """All visible commands not claimed by a curated category, including nested commands."""
        covered: set[str] = set()
        for key, sec in RPG_SECTIONS.items():
            if sec.get("dynamic"):
                continue
            if sec.get("dynamic_gm"):
                covered.update(cmd.qualified_name for cmd in self.rpg_gm_commands())
                continue
            if sec.get("dynamic_owner"):
                covered.update(cmd.qualified_name for cmd in self.rpg_owner_commands())
                continue
            if sec.get("dynamic_rpg_admin"):
                covered.update(cmd.qualified_name for cmd in self.rpg_admin_commands())
                continue
            for name in sec.get("commands", []):
                cmd = self.bot.get_command(name)
                if cmd is None:
                    continue
                covered.add(cmd.qualified_name)
                if isinstance(cmd, commands.Group):
                    covered.update(child.qualified_name for child in cmd.walk_commands())
        return [cmd for cmd in self._all_rpg_commands() if cmd.qualified_name not in covered]

    def rpg_commands(self, key: str) -> list[commands.Command]:
        sec = RPG_SECTIONS[key]
        if sec.get("dynamic"):
            return self.rpg_other_commands()
        if sec.get("dynamic_gm"):
            return self.rpg_gm_commands()
        if sec.get("dynamic_owner"):
            return self.rpg_owner_commands()
        if sec.get("dynamic_rpg_admin"):
            return self.rpg_admin_commands()

        out: list[commands.Command] = []
        seen: set[str] = set()
        for name in sec["commands"]:
            cmd = self.bot.get_command(name)
            if cmd is None:
                continue
            candidates = [cmd]
            if isinstance(cmd, commands.Group):
                candidates.extend(cmd.walk_commands())
            for candidate in candidates:
                if candidate.hidden or candidate.qualified_name in seen:
                    continue
                if candidate.cog and not self.can_see_cog(candidate.cog):
                    continue
                seen.add(candidate.qualified_name)
                out.append(candidate)
        # Keep parent groups before their subcommands, with stable alphabetical ordering.
        return sorted(out, key=lambda cmd: (cmd.qualified_name.count(" "), cmd.qualified_name.lower()))

    def line_for(self, cmd: commands.Command) -> str:
        sig = f" {cmd.signature}" if cmd.signature else ""
        readable = self.readable_command_name(cmd)
        compact_name = cmd.qualified_name.replace(" ", "")
        full_forms = f"`{self.prefix} {readable}{sig}` / `{self.prefix}{compact_name}{sig}`"
        short_alias = min(cmd.aliases, key=lambda alias: (len(alias), alias)) if cmd.aliases else None
        short_forms = ""
        if short_alias:
            short_path = (
                f"{cmd.parent.qualified_name} {short_alias}"
                if cmd.parent else short_alias
            )
            short_compact = short_path.replace(" ", "")
            short_forms = (
                f" · short: `{self.prefix} {short_path}` / "
                f"`{self.prefix}{short_compact}`"
            )
        if self.is_bottyrpg_command(cmd):
            emoji = "💠" if isinstance(cmd, commands.Group) else "🔷"
            raw_brief = cmd.brief or cmd.short_doc or (cmd.help.splitlines()[0] if cmd.help else "")
            brief = _gettext(raw_brief) if raw_brief else "No brief help available"
            brief = brief.replace("{prefix}", self.prefix)
            return _trim(f"{emoji} {full_forms}{short_forms} – {brief}")
        desc = getattr(cmd, "description", "") or cmd.short_doc or ""
        return _trim(f"🔹 {full_forms}{short_forms} – {desc}")


# ── Embed builders ────────────────────────────────────────────────────────────

def build_home(h: HelpContext) -> discord.Embed:
    e = discord.Embed(
        title=("🔒 Botty Owner Command Menu" if h.owner_mode else "📖 Botty Command Menu"),
        description=(
            ("Private owner controls and administration tools. " if h.owner_mode else
             "I'm an AI chat bot **and** a full RPG. ")
            + "Use the categories below to browse commands, "
            + f"or `{h.prefix} {'ownerhelp' if h.owner_mode else 'help'} <command or module>` for details "
            + f"(`{h.prefix}{'ownerhelp' if h.owner_mode else 'help'}` also works). "
            + ("" if h.owner_mode else f"Slash form: `/help topic:<command or module>`. ")
            + f"My prefix is `{h.prefix}`."
        ),
        color=COLOR,
    )

    for key, sec in h.botty_sections.items():
        lines = [h.line_for(command) for command in h.botty_commands(key)]
        lines.append(f"*{sec['description']}*")
        _add_lines_field(e, f"{sec['emoji']} {sec['label']}", lines)

    if h.bottyrpg_on:
        cogs = h.bottyrpg_cogs()
        e.add_field(
            name="⚔️ BottyRPG – the RPG",
            value=(
                f"New here? `{h.prefix}create` / `{h.prefix} create` makes a character, "
                f"`{h.prefix}profile` / `{h.prefix} profile` shows it, "
                f"`{h.prefix}adventure 1` / `{h.prefix} adventure 1` sends it questing, "
                f"`{h.prefix}crates` / `{h.prefix} crates` opens loot.\n"
                "Pick a category below from the dropdown, or run "
                f"`{h.prefix} {'ownerhelp' if h.owner_mode else 'help'} <command or module>`."
            ),
            inline=False,
        )
        secs = h.rpg_sections()
        if secs:
            lines = []
            for key, sec in secs.items():
                n = len(h.rpg_commands(key))
                lines.append(f"{sec['emoji']} **{sec['label'].replace('BottyRPG – ', '')}** ({n}) – {sec['description']}")
            _add_lines_field(e, "Categories", lines)
        names = [c.qualified_name for c in cogs]
        if names:
            rows = [names[i : i + 3] for i in range(0, len(names), 3)]
            width = max(len(n) for n in names)
            table = "\n".join("".join(n.ljust(width + 2) for n in row).rstrip() for row in rows)
            # keep within the 1024 char field limit
            if len(table) > 1000:
                table = table[:997] + "..."
            e.add_field(name=f"All modules ({len(names)})", value=f"```{table}```", inline=False)
    else:
        e.add_field(
            name="⚔️ BottyRPG – offline",
            value=(
                "The RPG module isn't running right now (needs Postgres + Redis: `docker compose up -d`, "
                "and `BOTTYRPG_ENABLED=1`). Only Botty's own commands are listed."
            ),
            inline=False,
        )

    footer = []
    if h.status.get("model"):
        footer.append(f"Ollama: {h.status['model']}")
    if h.status.get("mode"):
        footer.append(f"mode: {h.status['mode']}")
    if h.status.get("thinking"):
        footer.append(f"thinking: {h.status['thinking']}")
    footer.append(
        f"Prefix: {h.prefix} • " + ("owner-only prefix help" if h.owner_mode else "slash commands work too")
    )
    e.set_footer(text=" • ".join(footer))
    return e


def build_botty_section(h: HelpContext, key: str) -> discord.Embed:
    sec = h.botty_sections[key]
    e = discord.Embed(title=f"{sec['emoji']} {sec['label']}", description=sec["description"], color=COLOR)
    lines = [h.line_for(c) for c in h.botty_commands(key)]
    if key == "owner":
        extra = []
        if h.status.get("mode"):
            extra.append(f"Current mode: `{h.status['mode']}`")
        if h.status.get("thinking"):
            extra.append(f"Thinking: `{h.status['thinking']}`")
        if extra:
            lines.append("\n" + " • ".join(extra))
    _add_lines_field(e, "Commands", lines or ["Nothing here."])
    e.set_footer(text=f"{h.prefix} {'ownerhelp' if h.owner_mode else 'help'} <command> for details")
    return e


def _build_command_page(
    h: HelpContext,
    title: str,
    description: str,
    cmds: list[commands.Command],
    page: int,
    colour: int,
) -> tuple[discord.Embed, int]:
    pages = max(1, math.ceil(len(cmds) / PER_PAGE))
    page = min(max(page, 1), pages)
    chunk = cmds[(page - 1) * PER_PAGE : page * PER_PAGE]
    e = discord.Embed(title=title, description=description, color=colour)
    lines = [h.line_for(cmd) for cmd in chunk]
    if lines:
        _add_lines_field(e, "Commands", lines)
    else:
        e.add_field(name="Commands", value="Nothing here.", inline=False)
    e.set_footer(text=f"{h.prefix} {'ownerhelp' if h.owner_mode else 'help'} <command> for details • Page {page}/{pages}")
    return e, pages


def build_rpg_section(h: HelpContext, key: str, page: int = 1) -> tuple[discord.Embed, int]:
    sec = RPG_SECTIONS[key]
    return _build_command_page(
        h,
        f"{sec['emoji']} {sec['label']}",
        sec["description"],
        h.rpg_commands(key),
        page,
        h.bottyrpg_colour,
    )


def build_cog_page(h: HelpContext, cog: commands.Cog, page: int) -> tuple[discord.Embed, int]:
    if cog.qualified_name == "Owner":
        cmds = h.rpg_owner_commands()
    elif cog.qualified_name == "RPGAdmin":
        cmds = h.rpg_admin_commands()
    else:
        cmds = h._visible_tree(cog)
    return _build_command_page(
        h,
        f"⚔️ [{cog.qualified_name.upper()}] – {len(cmds)} commands",
        (f"Owner-only commands in the {cog.qualified_name} module, including hidden tools."
         if cog.qualified_name in ("Owner", "RPGAdmin") else
         f"All visible commands in the {cog.qualified_name} module, including subcommands."),
        cmds,
        page,
        h.bottyrpg_colour,
    )


def build_command_help(h: HelpContext, cmd: commands.Command) -> discord.Embed:
    idle = h.is_bottyrpg_command(cmd)
    sig = f" {cmd.signature}" if cmd.signature else ""
    cog_tag = f"[{cmd.cog.qualified_name.upper()}] " if cmd.cog else ""
    pre = h.prefix
    if idle:
        body = _gettext(cmd.help) if cmd.help else "No help available"
        body = body.replace("{prefix}", h.prefix)
        colour = h.bottyrpg_colour
    else:
        body = getattr(cmd, "description", "") or cmd.help or "No help available"
        colour = COLOR.value
    readable = h.readable_command_name(cmd) if idle else cmd.qualified_name
    compact_name = cmd.qualified_name.replace(" ", "")
    e = discord.Embed(title=f"{cog_tag}{pre} {readable}{sig}", description=body[:4000], color=colour)
    e.add_field(
        name="Full forms",
        value=f"`{pre} {readable}{sig}` / `{pre}{compact_name}{sig}`",
        inline=False,
    )
    if cmd.aliases:
        alias_lines = []
        for alias in cmd.aliases:
            alias_path = f"{cmd.parent.qualified_name} {alias}" if cmd.parent else alias
            alias_compact = alias_path.replace(" ", "")
            alias_lines.append(f"`{h.prefix} {alias_path}` / `{h.prefix}{alias_compact}`")
        e.add_field(name="Short forms", value="\n".join(alias_lines)[:1024], inline=False)
    if isinstance(cmd, commands.Group) and cmd.commands:
        subs = "\n".join(h.line_for(c) for c in cmd.commands if not c.hidden)
        if subs:
            e.add_field(name="Subcommands", value=subs[:1024], inline=False)
    if not idle:
        e.set_footer(text=f"Slash version: /{cmd.qualified_name}")
    return e


# ── Interactive menu ──────────────────────────────────────────────────────────

class SectionSelect(discord.ui.Select):
    def __init__(self, options: list[discord.SelectOption], placeholder: str, row: int):
        super().__init__(placeholder=placeholder, options=options, min_values=1, max_values=1, row=row)

    async def callback(self, interaction: discord.Interaction):
        view: HelpView = self.view  # type: ignore[assignment]
        view.section = self.values[0]
        view.page = 1
        await view.refresh(interaction)


class HelpView(discord.ui.View):
    def __init__(self, h: HelpContext):
        super().__init__(timeout=MENU_TIMEOUT)
        self.h = h
        self.section = HOME_KEY
        self.page = 1
        self.pages = 1
        self.message: Optional[discord.Message] = None
        self._build_selects()

    # -- components --------------------------------------------------------
    def _build_selects(self):
        opts: list[discord.SelectOption] = [
            discord.SelectOption(label="Home", value=HOME_KEY, emoji="🏠", description="Overview of everything"),
        ]
        for key, sec in self.h.botty_sections.items():
            opts.append(discord.SelectOption(label=sec["label"], value=f"botty:{key}", emoji=sec["emoji"],
                                             description=_trim(sec["description"], 100)))
        for key, sec in self.h.rpg_sections().items():
            opts.append(discord.SelectOption(label=sec["label"], value=f"rpg:{key}", emoji=sec["emoji"],
                                             description=_trim(sec["description"], 100)))
        for cog in self.h.bottyrpg_cogs():
            if self.h.owner_mode and cog.qualified_name == "Owner":
                n = len(self.h.rpg_owner_commands())
            elif self.h.owner_mode and cog.qualified_name == "RPGAdmin":
                n = len(self.h.rpg_admin_commands())
            else:
                n = len([c for c in cog.get_commands() if not c.hidden])
            opts.append(discord.SelectOption(label=f"Module – {cog.qualified_name}", value=f"cog:{cog.qualified_name}",
                                             emoji="⚔️", description=f"{n} command{'s' if n != 1 else ''}"))
        chunks = [opts[i : i + 25] for i in range(0, len(opts), 25)][:4]  # rows 0-3, buttons on row 4
        for i, chunk in enumerate(chunks):
            placeholder = "Browse help…" if len(chunks) == 1 else f"Browse help… ({i + 1}/{len(chunks)})"
            self.add_item(SectionSelect(chunk, placeholder, row=i))

    def _sync_buttons(self):
        paged = (self.section.startswith("cog:") or self.section.startswith("rpg:")) and self.pages > 1
        self.prev_btn.disabled = not paged or self.page <= 1
        self.next_btn.disabled = not paged or self.page >= self.pages

    # -- rendering ---------------------------------------------------------
    def render(self) -> discord.Embed:
        h = self.h
        if self.section == HOME_KEY:
            self.pages = 1
            return build_home(h)
        if self.section.startswith("botty:"):
            self.pages = 1
            return build_botty_section(h, self.section.split(":", 1)[1])
        if self.section.startswith("rpg:"):
            key = self.section.split(":", 1)[1]
            if key in h.rpg_sections():
                embed, self.pages = build_rpg_section(h, key, self.page)
                self.page = min(self.page, self.pages)
                return embed
        if self.section.startswith("cog:"):
            cog = h.find_cog(self.section.split(":", 1)[1])
            if cog is not None:
                embed, self.pages = build_cog_page(h, cog, self.page)
                self.page = min(self.page, self.pages)
                return embed
        self.pages = 1
        return build_home(h)

    async def refresh(self, interaction: discord.Interaction):
        # Acknowledge the component interaction immediately; rendering/editing can exceed
        # Discord's short interaction response deadline on a busy bot.
        embed = self.render()
        self._sync_buttons()
        if not interaction.response.is_done():
            await interaction.response.defer()
        await interaction.edit_original_response(embed=embed, view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.h.author.id:
            return True
        command = "ownerhelp" if self.h.owner_mode else "help"
        await interaction.response.send_message(
            f"This help menu belongs to someone else – run `{self.h.prefix} {command}` yourself.",
            ephemeral=True,
        )
        return False

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True  # type: ignore[attr-defined]
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass

    # -- buttons (row 4) ---------------------------------------------------
    @discord.ui.button(label="Prev", emoji="◀️", style=discord.ButtonStyle.blurple, row=4, disabled=True)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page = max(1, self.page - 1)
        await self.refresh(interaction)

    @discord.ui.button(label="Home", emoji="🏠", style=discord.ButtonStyle.grey, row=4)
    async def home_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.section, self.page = HOME_KEY, 1
        await self.refresh(interaction)

    @discord.ui.button(label="Next", emoji="▶️", style=discord.ButtonStyle.blurple, row=4, disabled=True)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page = min(self.pages, self.page + 1)
        await self.refresh(interaction)

    @discord.ui.button(label="Close", emoji="✖️", style=discord.ButtonStyle.red, row=4)
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(view=None)


# ── The cog ───────────────────────────────────────────────────────────────────

class BottyHelp(commands.Cog, name="BottyHelp"):
    def __init__(self, bot: commands.Bot, status_fn: Optional[Callable[[], dict]] = None):
        self.bot = bot
        self.status_fn = status_fn

    def _topics(self, h: HelpContext) -> list[str]:
        names: list[str] = list(h.botty_sections.keys()) + list(h.rpg_sections().keys())
        names += [c.qualified_name for key in h.botty_sections for c in h.botty_commands(key)]
        for cog in h.bottyrpg_cogs():
            names.append(cog.qualified_name.lower())
            for cmd in cog.walk_commands():
                if not cmd.hidden or (h.owner_mode and h.is_owner and cog.qualified_name == "Owner"):
                    names.append(cmd.qualified_name)
        if h.is_game_master or (h.is_owner and h.owner_mode):
            names.extend(cmd.qualified_name for cmd in h.rpg_gm_commands())
        if h.owner_mode and h.is_owner:
            names.extend(cmd.qualified_name for cmd in h.rpg_owner_commands())
            names.extend(cmd.qualified_name for cmd in h.rpg_admin_commands())
        seen, out = set(), []
        for n in names:
            if n not in seen:
                seen.add(n)
                out.append(n)
        return out

    @commands.hybrid_command(
        name="help",
        aliases=["rpghelp"],
        description="Show every Botty and BottyRPG command, or help for one command/module.",
    )
    @app_commands.describe(topic="A command (e.g. mode, adventure, guild create) or module (e.g. crates). Leave empty for the menu.")
    async def help_command(self, ctx: commands.Context, *, topic: Optional[str] = None):
        await self._show_help(ctx, topic, owner_mode=False)

    @commands.command(name="ownerhelp", aliases=["oh"], hidden=True)
    @commands.is_owner()
    async def owner_help_command(self, ctx: commands.Context, *, topic: Optional[str] = None):
        """Show private owner-only commands and administration tools."""
        await self._show_help(ctx, topic, owner_mode=True)

    async def _show_help(
        self, ctx: commands.Context, topic: Optional[str], *, owner_mode: bool
    ):
        h = HelpContext(ctx, self.status_fn, owner_mode=owner_mode)

        if not topic:
            view = HelpView(h)
            embed = view.render()
            view._sync_buttons()
            if owner_mode:
                await self._send_menu(ctx, view, private=True)
            else:
                view.message = await ctx.send(embed=embed, view=view, ephemeral=True)
            return

        t = topic.strip()
        if t.startswith("/"):
            t = t[1:].strip()
        # allow "<prefix>mode" as well as "mode", but never strip a letter prefix (b -> "battle" would break)
        if h.prefix and not h.prefix[0].isalnum() and t.startswith(h.prefix):
            t = t[len(h.prefix):].strip()
        low = t.lower()
        if low.startswith(("module ", "module:")):
            low = low[7:].strip()

        # 1) Botty sections / the BottyRPG hub
        if low in h.botty_sections:
            return await self._send_help_response(
                ctx, owner_mode, embed=build_botty_section(h, low)
            )
        if low in h.rpg_sections():
            view = HelpView(h)
            view.section = f"rpg:{low}"
            return await self._send_menu(ctx, view, private=owner_mode)
        if low in RPG_SECTIONS:  # owner-only section asked for by someone else
            return await self._send_help_response(
                ctx, owner_mode, content="You don't have access to that section."
            )
        if low in (BOTTYRPG_HUB_KEY, "rpg", "bottyrpg"):
            view = HelpView(h)
            return await self._send_menu(ctx, view, private=owner_mode)

        # 2) a concrete command (supports sub-commands: "guild create")
        cmd = self.bot.get_command(low)
        if cmd is not None and h.is_owner_command(cmd) and not owner_mode:
            cmd = None
        owner_private = cmd is not None and h.is_owner_command(cmd)
        owner_can_view_hidden = cmd is not None and owner_mode and h.is_owner and (
            owner_private or bool(cmd.cog and cmd.cog.qualified_name == "Owner")
        )
        gm_can_view_hidden = cmd is not None and h._has_gm_check(cmd) and (
            h.is_game_master or (h.is_owner and owner_mode)
        )
        if cmd is not None and (not cmd.hidden or owner_can_view_hidden or gm_can_view_hidden):
            if owner_private and not (h.is_owner and owner_mode):
                return await self._send_help_response(
                    ctx, owner_mode, content="You don't have access to that command."
                )
            if cmd.cog and not h.can_see_cog(cmd.cog):
                return await self._send_help_response(
                    ctx, owner_mode, content="You don't have access to that command."
                )
            if h._has_gm_check(cmd) and not (h.is_game_master or (h.is_owner and owner_mode)):
                return await ctx.send("You don't have access to that command.", ephemeral=True)
            return await self._send_help_response(
                ctx, owner_mode, embed=build_command_help(h, cmd)
            )

        # 3) an BottyRPG module
        cog = h.find_cog(low)
        if cog is not None:
            view = HelpView(h)
            view.section = f"cog:{cog.qualified_name}"
            return await self._send_menu(ctx, view, private=owner_mode)

        # 4) nothing matched -> suggest
        close = difflib.get_close_matches(low, self._topics(h), n=5, cutoff=0.5)
        msg = f"No command or module called `{t}`."
        if close:
            msg += " Did you mean: " + ", ".join(f"`{c}`" for c in close) + "?"
        help_name = "ownerhelp" if owner_mode else "help"
        msg += f"\nRun `{h.prefix} {help_name}` with no topic to browse categories."
        await self._send_help_response(ctx, owner_mode, content=msg)

    async def _send_help_response(
        self, ctx: commands.Context, owner_mode: bool, *, content: str | None = None,
        embed: discord.Embed | None = None,
    ):
        if owner_mode:
            try:
                message = await ctx.author.send(content=content, embed=embed)
            except discord.Forbidden:
                return await ctx.send(
                    "I couldn't DM you the private owner help. Enable DMs from server members and try again.",
                    ephemeral=True,
                )
            if ctx.guild and getattr(ctx, "message", None):
                try:
                    await ctx.message.add_reaction("📬")
                except discord.HTTPException:
                    pass
            return message
        return await ctx.send(content=content, embed=embed, ephemeral=True)

    async def _send_menu(
        self, ctx: commands.Context, view: HelpView, *, private: bool = False
    ):
        embed = view.render()
        view._sync_buttons()
        if private:
            try:
                view.message = await ctx.author.send(embed=embed, view=view)
            except discord.Forbidden:
                await ctx.send(
                    "I couldn't DM you the private owner help. Enable DMs from server members and try again.",
                    ephemeral=True,
                )
                return
            if ctx.guild and getattr(ctx, "message", None):
                try:
                    await ctx.message.add_reaction("📬")
                except discord.HTTPException:
                    pass
        else:
            view.message = await ctx.send(embed=embed, view=view, ephemeral=True)

    @help_command.autocomplete("topic")
    async def help_topic_autocomplete(self, interaction: discord.Interaction, current: str):
        class _Shim:  # minimal ctx so HelpContext can resolve permissions
            def __init__(self, i):
                self.bot, self.author = i.client, i.user

        h = HelpContext(_Shim(interaction), None)  # type: ignore[arg-type]
        cur = current.lower().strip()
        topics = self._topics(h)
        matches = [t for t in topics if cur in t.lower()] if cur else topics
        return [app_commands.Choice(name=t[:100], value=t[:100]) for t in matches[:25]]


async def setup(bot: commands.Bot, status_fn: Optional[Callable[[], dict]] = None):
    await bot.add_cog(BottyHelp(bot, status_fn))
