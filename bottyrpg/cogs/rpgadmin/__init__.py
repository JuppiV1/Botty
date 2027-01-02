"""
BottyRPG owner/admin tools.

Every command in this cog is locked to the bot owner (Botty's ``owner_id``).
Nobody else can run them, not even game masters or server admins.

    %gm                              -> usage
    %gm money  <user> <amount>       -> give (or take, if negative) money
    %gm xp     <user> <amount>       -> give (or take) XP
    %gm level  <user> <1-30>         -> set a character to an exact level
    %gm weapon <user> <type> <stat> [value] [name...]
    %gm class  <user> <1|2|both> <class name|none>  -> set class slot(s)
    %gm race   <user> <Human|Dwarf|Elf|Orc|Jikill>
    %gm follow <user> <god name|none>  -> tie a player to a god (or make them godless)
    %gm makegod <user> [god name]    -> turn a player INTO a god (existing god, or a new one)
    %gm unmakegod <god name>         -> take a god back from its player (keeps the god)
    %gm equip  <user> <item id>      -> force-equip an item the user owns (swaps out conflicts)
    %gm crate  <user> <rarity> <amount>
    %gm booster <user> <money|time|luck> <amount>
    %gm look   <user>                -> peek at a character's numbers
    %gm raidstats <user> <damage|defense|both> <multiplier>  -> set raid multipliers (no cooldown/cost)
    %gm create <user> [name]         -> make a character for someone who has none
    %gm god [list|add|edit|remove]   -> manage the gods players can follow (see below)
    %gm godspawn [list|add|remove] -> view / manage god raid spawns

"""
import logging
import re

import discord

from discord.ext import commands

from bottyrpg.classes.classes import ALL_CLASSES, ALL_CLASSES_TYPES, get_class_evolves
from bottyrpg.classes.converters import CrateRarity, UserWithCharacter
from bottyrpg.classes.items import ItemType
from bottyrpg.utils import weapon_names
from bottyrpg.utils.checks import is_rpg_admin
from bottyrpg.utils.gods_store import MIN_GODS, save_gods
from bottyrpg.utils.godspawns_store import MAX_SPAWNS, load_spawns, save_spawns
from bottyrpg.utils.misc import levels, xptolevel

log = logging.getLogger("bottyrpg.rpgadmin")

MAX_MONEY_STEP = 10**12  # per-command cap, keeps typos from overflowing the bigint column
MAX_XP_STEP = 10_000_000
XP_CAP = 2_147_483_647  # profile.xp is a 32-bit integer column
MAX_STAT = 100  # same range the game masters' item command uses
MAX_ITEM_VALUE = 100_000_000
MAX_CRATES = 100_000
MAX_BOOSTERS = 10_000
MAX_RAID_MULT = 1000  # raid multiplier cap (column is numeric; normal play is ~1.0-10.0)
RACES = ["Human", "Dwarf", "Elf", "Orc", "Jikill"]
BOOSTER_COLUMNS = {"money": "money_booster", "time": "time_booster", "luck": "luck_booster"}


class RPGAdmin(commands.Cog, name="RPGAdmin"):
    """Owner-only BottyRPG tools: hand out money, XP, levels, weapons, crates and boosters."""

    def __init__(self, bot):
        self.bot = bot

    # --- helpers -----------------------------------------------------------
    def _audit(self, ctx, text: str) -> None:
        log.warning("gm by %s (%s): %s", ctx.author, ctx.author.id, text)

    async def _done(self, ctx, text: str):
        self._audit(ctx, text)
        await ctx.send(embed=discord.Embed(description=text, colour=0xB8BBFF))

    @staticmethod
    def _check_range(value: int, low: int, high: int, what: str):
        if not low <= value <= high:
            raise commands.BadArgument(f"{what} must be between {low:,} and {high:,}.")

    # --- group ---------------------------------------------------------------
    @is_rpg_admin()
    @commands.group(
        name="gm",
        invoke_without_command=True,
        hidden=True,
        brief="Owner-only: give money, XP, levels, weapons, crates, boosters.",
    )
    async def gm(self, ctx):
        """Owner-only BottyRPG tools. Only the bot owner can use any of these.

        Subcommands: `money`, `xp`, `level`, `weapon`, `equip`, `class`, `race`, `follow`, `makegod`, `crate`, `booster`, `look`, `raidstats`, `create`."""
        p = ctx.clean_prefix
        await ctx.send(
            embed=discord.Embed(
                title="BottyRPG admin",
                colour=0xB8BBFF,
                description=(
                    f"`{p}gm money <user> <amount>`\n"
                    f"`{p}gm xp <user> <amount>`\n"
                    f"`{p}gm level <user> <1-30>`\n"
                    f"`{p}gm weapon <user> <type> <stat> [value] [name]`\n"
                    f"`{p}gm equip <user> <item id>` - equip an item they own\n"
                    f"`{p}gm class <user> <1|2|both> <class|none>`\n"
                    f"`{p}gm race <user> <race>`\n"
                    f"`{p}gm follow <user> <god|none>` - tie a player to a god\n"
                    f"`{p}gm makegod <user> [god name]` - turn a player into a god\n"
                    f"`{p}gm unmakegod <god name>`\n"
                    f"`{p}gm crate <user> <rarity> <amount>`\n"
                    f"`{p}gm booster <user> <money|time|luck> <amount>`\n"
                    f"`{p}gm look <user>`\n"
                    f"`{p}gm raidstats <user> <damage|defense|both> <multiplier>`\n"
                    f"`{p}gm create <user> [name]` - make a profile for someone\n"
                    f"`{p}gm god` - list, add, edit or remove gods\n\n"
                    f"Negative amounts take things away. Users need a character (`{p}create`)."
                ),
            )
        )

    # --- money ----------------------------------------------------------------
    @gm.command(name="money", brief="Give (or take) money.")
    async def ra_money(self, ctx, user: UserWithCharacter, amount: int):
        """`<user>` a user with a character, `<amount>` money to add (negative removes; balance never drops below 0)."""
        self._check_range(amount, -MAX_MONEY_STEP, MAX_MONEY_STEP, "Amount")
        new = await self.bot.pool.fetchval(
            'UPDATE profile SET "money"=GREATEST("money"+$1, 0) WHERE "user"=$2 RETURNING "money";',
            amount,
            user.id,
        )
        await self._done(ctx, f"{amount:+,} money for **{user}** (now **${new:,}**).")

    # --- xp / level ---------------------------------------------------------------
    @gm.command(name="xp", brief="Give (or take) XP.")
    async def ra_xp(self, ctx, user: UserWithCharacter, amount: int):
        """`<user>` a user with a character, `<amount>` XP to add (negative removes).

        This only changes the XP number; it does not trigger level-up rewards."""
        self._check_range(amount, -MAX_XP_STEP, MAX_XP_STEP, "Amount")
        new = await self.bot.pool.fetchval(
            'UPDATE profile SET "xp"=LEAST(GREATEST("xp"+$1, 0), $3) WHERE "user"=$2 RETURNING "xp";',
            amount,
            user.id,
            XP_CAP,
        )
        await self._done(
            ctx, f"{amount:+,} XP for **{user}** (now {new:,} XP, level **{xptolevel(new)}**)."
        )

    @gm.command(name="level", brief="Set a character to an exact level.")
    async def ra_level(self, ctx, user: UserWithCharacter, level: int):
        """`<user>` a user with a character, `<level>` 1-30. Sets their XP to that level's threshold."""
        self._check_range(level, 1, 30, "Level")
        xp = levels[level]
        await self.bot.pool.execute('UPDATE profile SET "xp"=$1 WHERE "user"=$2;', xp, user.id)
        await self._done(ctx, f"**{user}** is now level **{level}** ({xp:,} XP).")

    # --- weapons ----------------------------------------------------------------------
    @gm.command(name="weapon", aliases=["item"], brief="Create a weapon/shield for someone.")
    async def ra_weapon(
        self,
        ctx,
        user: UserWithCharacter,
        item_type: str,
        stat: int,
        value: int = 0,
        *,
        name: str = "",
    ):
        """`<user>` a user with a character
        `<type>` Sword, Shield, Axe, Wand, Dagger, Knife, Spear, Bow, Hammer, Scythe or Howlet
        `<stat>` damage (armor for shields), 0-100
        `[value]` shop value, default 0
        `[name]` item name, a random fantasy name if left out"""
        kind = ItemType.from_string(item_type.title())
        if kind is None:
            raise commands.BadArgument(
                "Invalid item type. Pick one of: " + ", ".join(t.value for t in ItemType)
            )
        self._check_range(stat, 0, MAX_STAT, "Stat")
        self._check_range(value, 0, MAX_ITEM_VALUE, "Value")
        name = (name.strip() or weapon_names.weapon_name(kind.value))[:100]
        is_shield = kind == ItemType.Shield
        item = await self.bot.create_item(
            name=name,
            value=value,
            type_=kind.value,
            damage=0 if is_shield else stat,
            armor=stat if is_shield else 0,
            hand=kind.get_hand().value,
            owner=user.id,
        )
        await self._done(
            ctx,
            f"Gave **{user}** a **{name}** ({kind.value}, {'armor' if is_shield else 'damage'} "
            f"{stat}, value ${value:,}) - item ID `{item['id']}`.",
        )

    @gm.command(name="equip", brief="Force-equip an item the user owns.")
    async def ra_equip(self, ctx, user: UserWithCharacter, item_id: int):
        """`<user>` a user with a character, `<item_id>` the ID of an item THEY own (from `gm weapon` or their inventory).

        Equips it right away, automatically unequipping whatever is in the way (same hand, two-handers)."""
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                item = await conn.fetchrow(
                    'SELECT * FROM allitems WHERE "id"=$1 AND "owner"=$2;', item_id, user.id
                )
                if item is None:
                    raise commands.BadArgument(f"{user} doesn't own an item with ID {item_id}.")
                equipped = await conn.fetch(
                    'SELECT ai.* FROM allitems ai JOIN inventory i ON (ai."id"=i."item") '
                    'WHERE ai."owner"=$1 AND i."equipped" IS TRUE ORDER BY ai."id";',
                    user.id,
                )
                if any(e["id"] == item_id for e in equipped):
                    return await ctx.send(f"`{item['name']}` is already equipped on **{user}**.")
                hand = item["hand"]
                remove = []
                if hand == "both":
                    remove = list(equipped)
                else:
                    remove = [e for e in equipped if e["hand"] == "both"]
                    rest = [e for e in equipped if e["hand"] != "both"]
                    if not remove:
                        same = [e for e in rest if hand != "any" and e["hand"] == hand]
                        if same:
                            remove = same[:1]
                        elif len(rest) >= 2:
                            anys = [e for e in rest if e["hand"] == "any"]
                            remove = (anys or rest)[:1]
                if remove:
                    await conn.execute(
                        'UPDATE inventory SET "equipped"=FALSE WHERE "item"=ANY($1);',
                        [e["id"] for e in remove],
                    )
                await conn.execute(
                    'UPDATE inventory SET "equipped"=TRUE WHERE "item"=$1;', item_id
                )
        swapped = (
            " (unequipped: " + ", ".join(f"`{e['name']}`" for e in remove) + ")" if remove else ""
        )
        await self._done(
            ctx, f"Equipped **{item['name']}** ({item['type']}, ID `{item_id}`) on **{user}**{swapped}."
        )

    # --- class / race / god ---------------------------------------------------------------
    @gm.command(name="class", aliases=["setclass"], brief="Set a player's class slot(s).")
    async def ra_class(self, ctx, user: UserWithCharacter, slot: str, *, class_name: str):
        """`<user>` a user with a character, `<slot>` 1, 2 or both, `<class_name>` any class or `none`.

        Examples: `gm class @u 1 Paladin`, `gm class @u both Dark Caster`, `gm class @u 2 none`.
        Any evolution stage can be set directly (e.g. Paladin, Assassin, Eternal Hero)."""
        slot = slot.lower()
        if slot not in ("1", "2", "both"):
            raise commands.BadArgument("`slot` must be 1, 2 or both.")
        wanted = class_name.strip().lower()
        if wanted in ("none", "no class", "noclass", "clear", "reset"):
            resolved = "No Class"
        else:
            resolved = next((n for n in ALL_CLASSES if n.lower() == wanted.replace("  ", " ")), None)
            if resolved is None:
                lines = "; ".join(
                    f"{line}: " + ", ".join(e.class_name() for e in get_class_evolves(t))
                    for line, t in ALL_CLASSES_TYPES.items()
                )
                raise commands.BadArgument(f"Unknown class. Options: {lines[:1500]} (or `none`).")
        classes = list(ctx.user_data["class"] or ["No Class", "No Class"])
        classes += ["No Class"] * (2 - len(classes))
        if slot in ("1", "both"):
            classes[0] = resolved
        if slot in ("2", "both"):
            classes[1] = resolved
        await self.bot.pool.execute(
            'UPDATE profile SET "class"=$1 WHERE "user"=$2;', classes[:2], user.id
        )
        await self._done(ctx, f"**{user}**'s classes are now **{classes[0]}** and **{classes[1]}**.")

    @gm.command(name="race", aliases=["setrace"], brief="Set a player's race.")
    async def ra_race(self, ctx, user: UserWithCharacter, race: str):
        """`<user>` a user with a character, `<race>` Human, Dwarf, Elf, Orc or Jikill."""
        resolved = next((r for r in RACES if r.lower() == race.lower()), None)
        if resolved is None:
            raise commands.BadArgument("Race must be one of: " + ", ".join(RACES))
        cv = ctx.user_data["cv"]
        if resolved != "Human" and (cv is None or cv < 0):
            cv = 0  # marks the race-question as answered
        await self.bot.pool.execute(
            'UPDATE profile SET "race"=$1, "cv"=$2 WHERE "user"=$3;', resolved, cv, user.id
        )
        await self._done(ctx, f"**{user}** is now a **{resolved}**.")

    @gm.command(name="follow", aliases=["tie", "setgod", "worship"], brief="Tie a player to a god.")
    async def ra_follow(self, ctx, user: UserWithCharacter, *, god: str):
        """`<user>` a user with a character, `<god>` a god's name (see `gm god list`) or `none` to make them godless.

        No confirmation, no reset-point cost. Their luck still changes with the weekly luck update."""
        if god.strip().lower() in ("none", "godless", "remove", "clear"):
            await self.bot.pool.execute(
                'UPDATE profile SET "god"=NULL, "favor"=0 WHERE "user"=$1;', user.id
            )
            return await self._done(ctx, f"**{user}** is now godless.")
        found = self._find_god(god)
        if found is None:
            names = ", ".join(g["name"] for g in self.bot.config.gods)
            raise commands.BadArgument(f"Unknown god. Options: {names}")
        await self.bot.pool.execute(
            'UPDATE profile SET "god"=$1 WHERE "user"=$2;', found["name"], user.id
        )
        await self._done(ctx, f"**{user}** now follows **{found['name']}**.")

    # --- crates / boosters ---------------------------------------------------------
    @gm.command(name="crate", aliases=["crates"], brief="Give (or take) crates.")
    async def ra_crate(self, ctx, user: UserWithCharacter, rarity: str, amount: int):
        """`<rarity>` common (c), uncommon (u), rare (r), magic (m/e/epic), legendary (l) or mystery (myst). Negative removes."""
        # Normalize in the command callback so rarity parsing is independent of
        # discord.py's converter ordering for the preceding UserWithCharacter arg.
        rarity = CrateRarity.normalize(rarity)
        self._check_range(amount, -MAX_CRATES, MAX_CRATES, "Amount")
        col = f"crates_{rarity}"  # rarity is validated by CrateRarity, so this is a fixed column name
        new = await self.bot.pool.fetchval(
            f'UPDATE profile SET "{col}"=GREATEST("{col}"+$1, 0) WHERE "user"=$2 RETURNING "{col}";',
            amount,
            user.id,
        )
        await self._done(ctx, f"{amount:+,} {rarity} crate(s) for **{user}** (now {new:,}).")

    @gm.command(name="booster", aliases=["boosters"], brief="Give (or take) boosters.")
    async def ra_booster(self, ctx, user: UserWithCharacter, kind: str, amount: int):
        """`<kind>` money, time or luck. Negative removes."""
        col = BOOSTER_COLUMNS.get(kind.lower())
        if col is None:
            raise commands.BadArgument("Kind must be `money`, `time` or `luck`.")
        self._check_range(amount, -MAX_BOOSTERS, MAX_BOOSTERS, "Amount")
        new = await self.bot.pool.fetchval(
            f'UPDATE profile SET "{col}"=GREATEST(COALESCE("{col}", 0)+$1, 0) WHERE "user"=$2 RETURNING "{col}";',
            amount,
            user.id,
        )
        await self._done(ctx, f"{amount:+,} {kind.lower()} booster(s) for **{user}** (now {new:,}).")

    # --- inspect -------------------------------------------------------------------------
    @gm.command(name="look", aliases=["stats"], brief="Peek at a character's numbers.")
    async def ra_look(self, ctx, user: UserWithCharacter):
        """Shows money, XP/level and consumables for a character (replies only to you, the owner)."""
        row = ctx.user_data  # filled in by UserWithCharacter
        crates = ", ".join(
            f"{r[:1].upper()}:{row[f'crates_{r}'] or 0}"
            for r in ("common", "uncommon", "rare", "magic", "legendary", "mystery")
        )
        items = await self.bot.pool.fetchval(
            'SELECT COUNT(*) FROM allitems WHERE "owner"=$1;', user.id
        )
        await ctx.send(
            embed=discord.Embed(
                title=f"{row['name']} ({user})",
                colour=0xB8BBFF,
                description=(
                    f"Money: **${row['money'] or 0:,}**\n"
                    f"XP: **{row['xp'] or 0:,}** (level {xptolevel(row['xp'] or 0)})\n"
                    f"Crates: {crates}\n"
                    f"Boosters: money {row['money_booster'] or 0}, time {row['time_booster'] or 0}, "
                    f"luck {row['luck_booster'] or 0}\n"
                    f"Items owned: {items}"
                ),
            )
        )

    # --- raid stats ----------------------------------------------------------------------
    @gm.command(name="raidstats", aliases=["raid"], brief="Set raid damage/defense multipliers.")
    async def ra_raidstats(self, ctx, user: UserWithCharacter, which: str, multiplier: float):
        """`<user>` a user with a character, `<which>` damage/defense/both, `<multiplier>` e.g. 5 or 2.5.

        Sets the value directly: no cost, no cooldown. Normal upgrades add 0.1 per level."""
        which = which.lower()
        cols = {
            "damage": ["atkmultiply"], "dmg": ["atkmultiply"], "atk": ["atkmultiply"],
            "defense": ["defmultiply"], "def": ["defmultiply"],
            "both": ["atkmultiply", "defmultiply"], "all": ["atkmultiply", "defmultiply"],
        }.get(which)
        if cols is None:
            raise commands.BadArgument("`which` must be damage, defense or both.")
        self._check_range(int(multiplier), 1, MAX_RAID_MULT, "Multiplier")
        value = round(multiplier, 1)
        sets = ", ".join(f'"{c}"=$1' for c in cols)
        row = await self.bot.pool.fetchrow(
            f'UPDATE profile SET {sets} WHERE "user"=$2 RETURNING "atkmultiply", "defmultiply";',
            value,
            user.id,
        )
        await self._done(
            ctx,
            f"Raid multipliers for **{user}** are now damage **x{row['atkmultiply']}**, "
            f"defense **x{row['defmultiply']}**.",
        )

    # --- create a character for someone ----------------------------------------------------
    @gm.command(name="create", aliases=["makechar", "profile"], brief="Create a character for someone.")
    async def ra_create(self, ctx, user: discord.User, *, name: str = ""):
        """`<user>` any Discord user (bots included) without a character, `[name]` defaults to their username (3-20 chars).

        Same starting kit as `create`: $100, Starter Sword and Starter Shield. No cooldown, no rules prompt."""
        name = (name or user.name).strip()
        if "`" in name:
            raise commands.BadArgument("Names may not contain backticks.")
        if not 3 <= len(name) <= 20:
            raise commands.BadArgument("Character names must be 3-20 characters (pass one explicitly).")
        async with self.bot.pool.acquire() as conn:
            if await conn.fetchval('SELECT 1 FROM profile WHERE "user"=$1;', user.id):
                raise commands.BadArgument(f"{user} already has a character.")
            async with conn.transaction():
                await conn.execute(
                    "INSERT INTO profile VALUES ($1, $2, $3, $4);", user.id, name, 100, 0
                )
                await self.bot.create_item(
                    name="Starter Sword", value=0, type_="Sword", damage=3.0, armor=0.0,
                    owner=user.id, hand="any", equipped=True, conn=conn,
                )
                await self.bot.create_item(
                    name="Starter Shield", value=0, type_="Shield", damage=0.0, armor=3.0,
                    owner=user.id, hand="left", equipped=True, conn=conn,
                )
        await self._done(
            ctx,
            f"Created character **{name}** for **{user}**. Set them up with gm money, level, raidstats, etc.",
        )

    # --- gods ---------------------------------------------------------------------------
    def _find_god(self, name: str):
        name = name.strip().lower()
        return next((g for g in self.bot.config.gods if g["name"].lower() == name), None)

    def _set_gods(self, gods: list) -> None:
        """Persist the list and refresh everything that reads it."""
        save_gods(gods)
        self.bot.config.gods = gods
        self.bot.gods = {g["user"]: g for g in gods}

    @staticmethod
    def _check_luck_range(low: float, high: float) -> None:
        if not 0.1 <= low <= high <= 3.0:
            raise commands.BadArgument("Luck must satisfy 0.1 <= low <= high <= 3.0.")

    @gm.group(name="god", aliases=["gods"], invoke_without_command=True, brief="Manage the gods.")
    async def gm_god(self, ctx):
        """Without a subcommand this lists the gods and their follower counts."""
        await ctx.invoke(self.gm_god_list)

    @gm_god.command(name="list", brief="List all gods.")
    async def gm_god_list(self, ctx):
        counts = {
            r["god"]: r["count"]
            for r in await self.bot.pool.fetch(
                'SELECT "god", COUNT(*) AS count FROM profile WHERE "god" IS NOT NULL GROUP BY "god";'
            )
        }
        lines = [
            f"**{g['name']}** - luck {g['boundary_low']:.2f}-{g['boundary_high']:.2f} - "
            f"{counts.get(g['name'], 0)} follower(s)\n> {g['description'][:120]}"
            for g in self.bot.config.gods
        ]
        p = ctx.clean_prefix
        lines.extend([
            f"`{p}gm god add \"Name\" <low> <high> [description]`",
            f"`{p}gm god edit \"Name\" <low> <high> [description]`",
            f"`{p}gm god remove <name>`",
        ])
        await self.bot.paginator.Paginator(
            entries=lines,
            title=f"Gods ({len(self.bot.config.gods)})",
            footer="Gods are unlimited; the follow picker automatically paginates.",
            length=8,
            colour=0xB8BBFF,
        ).paginate(ctx)

    @gm_god.command(name="add", aliases=["create"], brief="Add a god.")
    async def gm_god_add(self, ctx, name: str, low: float, high: float, *, description: str = "A mysterious god."):
        """`<name>` (use "quotes" if it has spaces), `<low>`/`<high>` the weekly luck range (0.1-3.0), optional description."""
        name = name.strip()
        if not 1 <= len(name) <= 50:
            raise commands.BadArgument("Name must be 1-50 characters.")
        if len(description) > 400:
            raise commands.BadArgument("Description may be at most 400 characters.")
        self._check_luck_range(low, high)
        if self._find_god(name):
            return await ctx.send(f"A god called **{name}** already exists.")
        used = {g["user"] for g in self.bot.config.gods}
        user_id = 900_000_000_000_000_001
        while user_id in used:
            user_id += 1
        god = {
            "name": name,
            "user": user_id,  # placeholder id; the gods dict is keyed by it
            "description": description,
            "boundary_low": round(low, 2),
            "boundary_high": round(high, 2),
        }
        self._set_gods([*self.bot.config.gods, god])
        await self._done(ctx, f"Added god **{name}** (luck {god['boundary_low']:.2f}-{god['boundary_high']:.2f}). Players can pick them with `{ctx.clean_prefix}follow`.")

    @gm_god.command(name="edit", aliases=["set"], brief="Change a god's luck range / description.")
    async def gm_god_edit(self, ctx, name: str, low: float, high: float, *, description: str = None):
        """`<name>` an existing god, new `<low>`/`<high>` luck range, optional new description. Takes effect at the next luck update."""
        god = self._find_god(name)
        if not god:
            return await ctx.send(f"No god called **{name}**.")
        self._check_luck_range(low, high)
        if description is not None and len(description) > 400:
            raise commands.BadArgument("Description may be at most 400 characters.")
        gods = [
            {**g, "boundary_low": round(low, 2), "boundary_high": round(high, 2),
             **({"description": description} if description is not None else {})}
            if g is god else g
            for g in self.bot.config.gods
        ]
        self._set_gods(gods)
        await self._done(ctx, f"**{god['name']}** now has luck {low:.2f}-{high:.2f}.")

    def _placeholder_id(self) -> int:
        used = {g["user"] for g in self.bot.config.gods}
        user_id = 900_000_000_000_000_001
        while user_id in used:
            user_id += 1
        return user_id

    @gm.command(name="makegod", aliases=["setgodplayer", "ascend"], brief="Turn a player into a god.")
    async def ra_makegod(self, ctx, user: UserWithCharacter, *, god: str = ""):
        """`<user>` a user with a character, `[god]` the god they become (an existing god, or a new name to create one;
        defaults to a new god named after their character).

        Being a god unlocks the god-only commands (god raids, `godtop`...). The god keeps its followers and luck range.
        A player can only be one god; a god can only have one player."""
        god = god.strip()
        existing = self._find_god(god) if god else None
        if any(g["user"] == user.id and g is not existing for g in self.bot.config.gods):
            current = self.bot.gods[user.id]["name"]
            raise commands.BadArgument(f"{user} is already the god **{current}**. Use `unmakegod {current}` first.")
        if existing is not None:
            gods = [{**g, "user": user.id} if g is existing else g for g in self.bot.config.gods]
            name = existing["name"]
            note = ""
        else:
            name = god or ctx.user_data["name"]
            if not 1 <= len(name) <= 50:
                raise commands.BadArgument("God names must be 1-50 characters.")
            gods = [
                *self.bot.config.gods,
                {
                    "name": name,
                    "user": user.id,
                    "description": f"{name}, an ascended mortal.",
                    "boundary_low": 0.7,
                    "boundary_high": 1.5,
                },
            ]
            note = " (new god, luck 0.70-1.50; change it with `gm god edit`)"
        self._set_gods(gods)
        # a god doesn't worship anybody
        await self.bot.pool.execute(
            'UPDATE profile SET "god"=NULL, "favor"=0 WHERE "user"=$1;', user.id
        )
        await self._done(ctx, f"**{user}** is now the god **{name}**{note}.")

    @gm.command(name="unmakegod", aliases=["descend"], brief="Take a god back from its player.")
    async def ra_unmakegod(self, ctx, *, god: str):
        """`<god>` a god currently played by a real user. The god stays (followers keep following) but the player is a mortal again."""
        found = self._find_god(god)
        if found is None:
            raise commands.BadArgument("No god with that name.")
        if found["user"] >= 900_000_000_000_000_000:
            raise commands.BadArgument(f"**{found['name']}** isn't played by a player.")
        player = found["user"]
        self._set_gods(
            [{**g, "user": self._placeholder_id()} if g is found else g for g in self.bot.config.gods]
        )
        await self._done(ctx, f"<@{player}> is no longer **{found['name']}**; the god lives on without a player.")

    @gm_god.command(name="remove", aliases=["delete"], brief="Remove a god.")
    async def gm_god_remove(self, ctx, *, name: str):
        """`<name>` the god to remove. Their followers become Godless (luck 1.0, favor 0) and can `{prefix}follow` again."""
        god = self._find_god(name)
        if not god:
            return await ctx.send(f"No god called **{name}**.")
        if len(self.bot.config.gods) <= MIN_GODS:
            return await ctx.send(f"There must be at least {MIN_GODS} gods; add another one first.")
        followers = await self.bot.pool.fetchval(
            'SELECT COUNT(*) FROM profile WHERE "god"=$1;', god["name"]
        )
        if not await ctx.confirm(
            f"Remove **{god['name']}**? {followers} follower(s) will become Godless (they keep their reset points)."
        ):
            return
        await self.bot.pool.execute(
            'UPDATE profile SET "god"=NULL, "favor"=0, "luck"=1.0 WHERE "god"=$1;', god["name"]
        )
        self._set_gods([g for g in self.bot.config.gods if g is not god])
        await self._done(ctx, f"Removed god **{god['name']}**; {followers} follower(s) are Godless now.")


    # --- god raid spawns ----------------------------------------------------------------
    @gm.group(name="godspawn", aliases=["spawns", "godspawns"], invoke_without_command=True,
              brief="Manage god raid spawns.")
    async def gm_godspawn(self, ctx):
        """Without a subcommand this lists the god raid spawns (built-in and custom)."""
        await ctx.invoke(self.gm_godspawn_list)

    @gm_godspawn.command(name="list", brief="List all god raid spawns.")
    async def gm_godspawn_list(self, ctx):
        p = ctx.clean_prefix
        gods = {g["name"]: g for g in self.bot.config.gods}

        def code(text: str) -> str:
            # the prefix may itself be a backtick, which would break a plain `code span`
            return f"`` {text} ``" if "`" in text else f"`{text}`"

        def who(god_name: str) -> str:
            g = gods.get(god_name)
            if g is None:
                return "god missing!"
            return "no player" if g["user"] >= 900_000_000_000_000_000 else f"played by <@{g['user']}>"

        lines = [
            code(p + "godspawn " + s["name"] + " <hp>")
            + f" - **{s['god']}** ({who(s['god'])}) - boss {s['boss']}, hits {s['min_dmg']}-{s['max_dmg']}"
            for s in load_spawns()
        ]
        embed = discord.Embed(title=f"God raid spawns ({len(lines)}/{MAX_SPAWNS})", colour=0xB8BBFF)
        embed.description = "\n".join(lines) or "None yet."
        embed.add_field(
            name="Manage",
            value=code(p + 'gm godspawn add "<god>" "<boss name>" <min dmg> <max dmg> [command name]')
            + "\n"
            + code(f"{p}gm godspawn remove <name>"),
            inline=False,
        )
        embed.set_footer(text="Only the god's player (or a GM) can start a spawn; followers of that god join.")
        await ctx.send(embed=embed)

    @gm_godspawn.command(name="add", aliases=["create"], brief="Add a custom god raid spawn.")
    async def gm_godspawn_add(self, ctx, god: str, boss: str, min_dmg: int, max_dmg: int, name: str = None):
        """`<god>` an existing god (their followers join), `<boss>` the boss's name, `<min_dmg>`/`<max_dmg>` the boss's
        hit range (1-5000), `[name]` the short command name; defaults to the god's name without spaces.
        Use "quotes" for names with spaces. Start it later with `godspawn <name> <hp>`."""
        found = self._find_god(god)
        if found is None:
            raise commands.BadArgument(f"No god called **{god}**. Create it first with `gm god add`, see `gm god list`.")
        name = (name or re.sub(r"[^a-z0-9_]", "", found["name"].lower()))[:30]
        if not name or not name.replace("_", "").isalnum():
            raise commands.BadArgument("Give a short command name (letters/digits/underscores) as the last argument.")
        name = name.lower()
        if name == "list":
            raise commands.BadArgument("That name is reserved; pick another as the last argument.")
        if not 1 <= len(boss) <= 60:
            raise commands.BadArgument("Boss name must be 1-60 characters.")
        if not 1 <= min_dmg <= max_dmg <= 5000:
            raise commands.BadArgument("Damage must satisfy 1 <= min <= max <= 5000.")
        spawns = load_spawns()
        if any(s["name"] == name for s in spawns):
            return await ctx.send(f"A spawn called **{name}** already exists.")
        if len(spawns) >= MAX_SPAWNS:
            return await ctx.send(f"There can be at most {MAX_SPAWNS} custom spawns.")
        spawns.append(
            {"name": name, "god": found["name"], "boss": boss, "min_dmg": min_dmg, "max_dmg": max_dmg}
        )
        save_spawns(spawns)
        await self._done(
            ctx, f"Added spawn **{name}** for **{found['name']}**. Start it with `{ctx.clean_prefix}godspawn {name} <hp>`."
        )

    @gm_godspawn.command(name="remove", aliases=["delete"], brief="Remove a god raid spawn.")
    async def gm_godspawn_remove(self, ctx, name: str):
        """`<name>` the spawn to delete."""
        name = name.strip().lower()
        spawns = load_spawns()
        if not any(s["name"] == name for s in spawns):
            return await ctx.send(f"No spawn called **{name}**.")
        save_spawns([s for s in spawns if s["name"] != name])
        await self._done(ctx, f"Removed spawn **{name}**.")

async def setup(bot):
    await bot.add_cog(RPGAdmin(bot))
