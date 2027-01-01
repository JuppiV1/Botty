"""
Hunting: random rarity encounters, stat checks, interactive boss fights, God Monsters,
and a separate fully tradable player market for all Hunting drops.
"""
import asyncio
import math
import random
from datetime import datetime, timezone

import discord
from asyncpg.exceptions import UniqueViolationError
from discord.ext import commands

from bottyrpg.classes.bot import Bot
from bottyrpg.utils.checks import has_char, is_god
from bottyrpg.utils.hunting import (
    MONSTERS, REWARD_RANGES, RARITIES, roll_god_monster, roll_rarity,
)
from bottyrpg.utils.godmonsters_store import (
    active_god_monsters, load_god_monsters, save_god_monsters,
)
from bottyrpg.utils.i18n import _, locale_doc
from bottyrpg.utils.misc import xptolevel

HUNT_COOLDOWN = 1800
MAX_MARKET_PRICE = 100_000_000
MARKET_FEE_RATE = 0.05
MAX_GOD_REWARD_VALUE = 5_000_000
MIN_GOD_MONSTER_HP = 1_000
MIN_GOD_MONSTER_ATTACK = 50
MIN_GOD_MONSTER_DEFENSE = 10


def format_timer(seconds: int | float) -> str:
    """Format a remaining duration as a clock timer (HH:MM:SS)."""
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def clean_quoted_text(value: str) -> str:
    """Remove one matching pair of quotes from keyword-only command text."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"\"", "'"}:
        return value[1:-1].strip()
    return value


class HuntBattleView(discord.ui.View):
    """One-turn-at-a-time controls for elite and higher Hunting encounters."""

    def __init__(self, user_id: int):
        super().__init__(timeout=90)
        self.user_id = user_id
        self.future = asyncio.get_running_loop().create_future()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "This hunt belongs to another player.", ephemeral=True
            )
            return False
        return True

    async def _choose(self, interaction: discord.Interaction, action: str):
        if not self.future.done():
            self.future.set_result(action)
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="Attack", style=discord.ButtonStyle.danger, emoji="⚔️")
    async def attack(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._choose(interaction, "attack")

    @discord.ui.button(label="Defend", style=discord.ButtonStyle.primary, emoji="🛡️")
    async def defend(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._choose(interaction, "defend")

    @discord.ui.button(label="Recover", style=discord.ButtonStyle.success, emoji="❤️")
    async def recover(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._choose(interaction, "recover")

    async def on_timeout(self):
        if not self.future.done():
            self.future.set_result(None)


class Hunting(commands.Cog):
    def __init__(self, bot: Bot):
        self.bot = bot

    async def _active_gods(self):
        return active_god_monsters(load_god_monsters(), self.bot.config.gods)

    async def _claim_cooldown(self, ctx):
        cooldown_key = f"cd:{ctx.author.id}:hunt"
        ttl = await self.bot.redis.execute_command("TTL", cooldown_key)
        if ttl and int(ttl) > 0:
            await ctx.send(f"You can hunt again in **{format_timer(int(ttl))}**.")
            return False
        lock_key = f"lock:{ctx.author.id}:hunt"
        locked = await self.bot.redis.execute_command(
            "SET", lock_key, "1", "EX", 3600, "NX"
        )
        if not locked:
            await ctx.send("You already have a hunt in progress.")
            return False
        return True

    async def _finish_cooldown(self, ctx, completed: bool):
        lock_key = f"lock:{ctx.author.id}:hunt"
        if completed:
            await self.bot.redis.execute_command(
                "SET", f"cd:{ctx.author.id}:hunt", "hunt", "EX", HUNT_COOLDOWN
            )
        await self.bot.redis.execute_command("DEL", lock_key)

    async def _record_result(self, user_id: int, won: bool, xp: int = 0):
        await self.bot.pool.execute(
            """INSERT INTO hunt_profile ("user", xp, hunts, wins, losses)
               VALUES ($1, $2, 1, $3, $4)
               ON CONFLICT ("user") DO UPDATE SET
                 xp=hunt_profile.xp+EXCLUDED.xp,
                 hunts=hunt_profile.hunts+1,
                 wins=hunt_profile.wins+EXCLUDED.wins,
                 losses=hunt_profile.losses+EXCLUDED.losses;""",
            user_id, xp, 1 if won else 0, 0 if won else 1,
        )

    async def _give_rewards(self, ctx, rarity: str, monster: dict, god_name=None):
        gold_range, xp_range = REWARD_RANGES[rarity]
        gold = random.randint(*gold_range)
        xp = random.randint(*xp_range)
        item_rewards = []

        if god_name:
            for reward in monster.get("rewards", []):
                if random.random() * 100 <= reward["chance"]:
                    item_rewards.append((reward["name"], reward["value"], "god relic", god_name))
        elif monster.get("drop"):
            name, value = monster["drop"]
            item_rewards.append((name, value, "material", None))

        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    'UPDATE profile SET "money"="money"+$1 WHERE "user"=$2;',
                    gold, ctx.author.id,
                )
                await conn.execute(
                    """INSERT INTO hunt_profile ("user", xp, hunts, wins, losses)
                       VALUES ($1, $2, 1, 1, 0)
                       ON CONFLICT ("user") DO UPDATE SET
                         xp=hunt_profile.xp+EXCLUDED.xp,
                         hunts=hunt_profile.hunts+1,
                         wins=hunt_profile.wins+1;""",
                    ctx.author.id, xp,
                )
                for name, value, item_type, item_god in item_rewards:
                    await conn.execute(
                        """INSERT INTO hunt_items
                           (owner, name, rarity, item_type, value, god_name, source_monster)
                           VALUES ($1,$2,$3,$4,$5,$6,$7);""",
                        ctx.author.id, name, rarity, item_type, value, item_god, monster["name"],
                    )
        return gold, xp, item_rewards

    async def _record_loss(self, user_id: int):
        # Hunting losses do not increase the RPG death counter and do not damage equipment.
        await self._record_result(user_id, False, 0)

    async def _battle(self, ctx, monster: dict, attack: int, defense: int):
        max_hp = max(100, min(1500, int((attack + defense) * 3)))
        player_hp = max_hp
        monster_hp = int(monster["hp"])
        recoveries = 2
        log_lines = []
        message = None

        for turn in range(1, 31):
            view = HuntBattleView(ctx.author.id)
            embed = discord.Embed(
                title=f"⚔️ {monster['name']}",
                description=(
                    f"**Your HP:** {player_hp}/{max_hp}\n"
                    f"**{monster['name']} HP:** {max(0, monster_hp)}/{monster['hp']}\n\n"
                    + ("\n".join(log_lines[-4:]) if log_lines else "Choose your action.")
                ),
                colour=discord.Colour.dark_red(),
            )
            if message is None:
                message = await ctx.send(embed=embed, view=view)
            else:
                await message.edit(embed=embed, view=view)

            action = await view.future
            if action is None:
                await message.edit(
                    content="The hunt timed out. You escaped without rewards.",
                    embed=None, view=None,
                )
                return False

            if action == "attack":
                dealt = max(1, int(attack * random.uniform(0.75, 1.15) - monster["defense"] * 0.30))
                monster_hp -= dealt
                log_lines.append(f"⚔️ You dealt **{dealt}** damage.")
            elif action == "defend":
                log_lines.append("🛡️ You brace for the next attack.")
            else:
                if recoveries > 0:
                    healed = min(max_hp - player_hp, max(1, int(max_hp * 0.18)))
                    player_hp += healed
                    recoveries -= 1
                    log_lines.append(f"❤️ You recovered **{healed} HP** ({recoveries} recoveries left).")
                else:
                    log_lines.append("❤️ You have no recoveries left; you brace instead.")
                    action = "defend"

            if monster_hp <= 0:
                await message.edit(
                    content=f"🏆 You defeated **{monster['name']}**!",
                    embed=None, view=None,
                )
                return True

            incoming = max(
                1,
                int(monster["attack"] * random.uniform(0.75, 1.10)
                    - defense * (0.55 if action == "defend" else 0.25)),
            )
            player_hp -= incoming
            log_lines.append(f"💥 {monster['name']} dealt **{incoming}** damage.")
            if player_hp <= 0:
                await message.edit(
                    content=f"💀 **{monster['name']}** defeated you. No rewards were lost because you had none to claim.",
                    embed=None, view=None,
                )
                return False

        if message:
            await message.edit(content="The battle ended in a draw. No rewards earned.", embed=None, view=None)
        return False

    @commands.group(name="hunt", invoke_without_command=True, brief="Go hunting for a random monster.")
    @has_char()
    @locale_doc
    async def hunt(self, ctx):
        _("""Start a hunt. The monster is selected randomly using your character level and Luck.
        Normal, Rare and Epic monsters use a stat-based success check. Elite, Super, Legendary and God Monsters use interactive turn-based combat.
        Hunting uses your equipped stats and Raid Attack/Defense multipliers. Failed hunts give no rewards, but do not increase deaths, injure you, or damage equipment.
        Successful hunts award gold, Hunting EXP and tradable drops. Pets are not Hunting rewards.
        The shared Hunting cooldown is 30 minutes.""")
        if not await self._claim_cooldown(ctx):
            return
        completed = False
        try:
            await self._run_hunt(ctx)
            completed = True
        finally:
            await self._finish_cooldown(ctx, completed)

    async def _run_hunt(self, ctx):
        profile = await self.bot.pool.fetchrow(
            'SELECT xp, luck, god FROM profile WHERE "user"=$1;', ctx.author.id
        )
        level = xptolevel(profile["xp"])
        gods = await self._active_gods()
        rarity = roll_rarity(level, float(profile["luck"]), bool(gods))
        god_name = None

        if rarity == "God":
            monster = roll_god_monster(gods, profile["god"])
            god_name = monster["god"]
        else:
            monster = random.choice(MONSTERS[rarity])

        attack, defense = await self.bot.get_raidstats(ctx.author)
        attack, defense = int(round(float(attack))), int(round(float(defense)))
        encounter_text = f"🔎 You encountered a **{rarity}** monster: **{monster['name']}**!"
        if god_name:
            encounter_text += f"\nThis monster belongs to **{god_name}**."
        if monster.get("description"):
            encounter_text += f"\n> {monster['description']}"
        await ctx.send(encounter_text)

        if rarity in ("Normal", "Rare", "Epic"):
            player_power = max(1, attack + defense)
            monster_power = max(1, monster["attack"] + monster["defense"])
            chance = max(5, min(95, 50 + (player_power / monster_power - 1) * 35))
            won = random.random() * 100 < chance
            await ctx.send(
                f"Your attack/defense power gives you a **{chance:.1f}%** chance to succeed."
            )
        else:
            won = await self._battle(ctx, monster, attack, defense)

        if not won:
            await self._record_loss(ctx.author.id)
            if rarity in ("Normal", "Rare", "Epic"):
                await ctx.send("The monster escaped or overpowered you. No rewards this time.")
            return

        gold, xp, items = await self._give_rewards(ctx, rarity, monster, god_name)
        reward_text = "\n".join(
            f"• **{name}** (item value ${value:,})" for name, value, _kind, _god in items
        ) or "• No item drop this time."
        await ctx.send(
            f"🏆 **Hunt successful!**\nGold: **${gold:,}**\nHunting EXP: **{xp:,}**\n"
            f"{reward_text}\nAll Hunting drops are tradable and can be listed with `{ctx.clean_prefix}hunt sell`."
        )

    @hunt.command(name="monsters", brief="View the monster rarity pools.")
    @has_char()
    async def hunt_monsters(self, ctx):
        gods = await self._active_gods()
        lines = []
        for rarity in RARITIES:
            names = (
                [m["name"] for m in gods]
                if rarity == "God"
                else [m["name"] for m in MONSTERS.get(rarity, [])]
            )
            lines.append(
                f"**{rarity} ({len(names)}):** "
                + (", ".join(names) if names else "None available")
            )
        await ctx.send(
            "**Hunting monster pools**\n" + "\n".join(lines)
            + "\nGods without an enabled registered monster and at least one reward are excluded."
        )

    @hunt.command(name="status", brief="View your Hunting progress.")
    @has_char()
    async def hunt_status(self, ctx):
        row = await self.bot.pool.fetchrow(
            'SELECT xp, hunts, wins, losses FROM hunt_profile WHERE "user"=$1;',
            ctx.author.id,
        )
        if not row:
            row = {"xp": 0, "hunts": 0, "wins": 0, "losses": 0}
        ttl = await self.bot.redis.execute_command("TTL", f"cd:{ctx.author.id}:hunt")
        cooldown = format_timer(ttl) if ttl and ttl > 0 else "Ready"
        await ctx.send(
            f"**Hunting status for {ctx.author.display_name}**\n"
            f"Hunting EXP: **{row['xp']:,}**\nHunts: **{row['hunts']}** · "
            f"Wins: **{row['wins']}** · Losses: **{row['losses']}**\n"
            f"Cooldown: **{cooldown}**"
        )

    @hunt.command(name="inventory", aliases=["bag"], brief="View your Hunting drops.")
    @has_char()
    async def hunt_inventory(self, ctx):
        rows = await self.bot.pool.fetch(
            """SELECT id, name, rarity, item_type, value, god_name, source_monster
               FROM hunt_items WHERE owner=$1 ORDER BY id DESC LIMIT 25;""",
            ctx.author.id,
        )
        if not rows:
            return await ctx.send("Your Hunting inventory is empty.")
        lines = []
        for item in rows:
            origin = f" · {item['god_name']}" if item["god_name"] else ""
            lines.append(
                f"`#{item['id']}` **{item['name']}** ({item['rarity']}{origin}) "
                f"— value ${item['value']:,}"
            )
        await ctx.send("**Your Hunting inventory**\n" + "\n".join(lines))

    @hunt.command(name="market", brief="Browse Hunting items for sale.")
    @has_char()
    async def hunt_market(self, ctx):
        rows = await self.bot.pool.fetch(
            """SELECT m.id AS listing, m.price, i.id AS item_id, i.name, i.rarity,
                      i.god_name, i.value, m.seller
               FROM hunt_market m JOIN hunt_items i ON i.id=m.item_id
               ORDER BY m.published DESC LIMIT 20;"""
        )
        if not rows:
            return await ctx.send("The Hunting market is empty.")
        lines = []
        for item in rows:
            god = f" · {item['god_name']}" if item["god_name"] else ""
            lines.append(
                f"Listing `#{item['listing']}` — **{item['name']}** ({item['rarity']}{god}) "
                f"· ${item['price']:,} · item `#{item['item_id']}`"
            )
        await ctx.send("**Hunting market**\n" + "\n".join(lines)
                       + f"\nBuy with `{ctx.clean_prefix}hunt buy <listing_id>`.")

    @hunt.command(name="sell", brief="List a Hunting item for sale.")
    @has_char()
    async def hunt_sell(self, ctx, item_id: int, price: int):
        if not 1 <= price <= MAX_MARKET_PRICE:
            return await ctx.send(f"Price must be between 1 and {MAX_MARKET_PRICE:,}.")
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                item = await conn.fetchrow(
                    "SELECT * FROM hunt_items WHERE id=$1 AND owner=$2 FOR UPDATE;",
                    item_id, ctx.author.id,
                )
                if not item:
                    return await ctx.send("You don't own that Hunting item.")
                existing = await conn.fetchval(
                    "SELECT id FROM hunt_market WHERE item_id=$1;", item_id
                )
                pending = await conn.fetchval(
                    "SELECT id FROM hunt_offers WHERE item_id=$1 LIMIT 1;", item_id
                )
                if existing:
                    return await ctx.send("That item is already listed.")
                if pending:
                    return await ctx.send("Cancel the pending direct offer before listing this item.")
                await conn.execute(
                    "INSERT INTO hunt_market (item_id, seller, price) VALUES ($1,$2,$3);",
                    item_id, ctx.author.id, price,
                )
        await ctx.send(f"Listed **{item['name']}** for **${price:,}**.")

    @hunt.command(name="unlist", brief="Remove your Hunting item from the market.")
    @has_char()
    async def hunt_unlist(self, ctx, listing_id: int):
        result = await self.bot.pool.execute(
            "DELETE FROM hunt_market WHERE id=$1 AND seller=$2;",
            listing_id, ctx.author.id,
        )
        if result.endswith("0"):
            return await ctx.send("You don't own that market listing.")
        await ctx.send("Your Hunting listing has been removed.")

    @hunt.command(name="buy", brief="Buy a Hunting item from the market.")
    @has_char()
    async def hunt_buy(self, ctx, listing_id: int):
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                listing = await conn.fetchrow(
                    """SELECT m.*, i.name, i.owner FROM hunt_market m
                       JOIN hunt_items i ON i.id=m.item_id
                       WHERE m.id=$1 AND i.owner=m.seller FOR UPDATE OF m, i;""",
                    listing_id,
                )
                if not listing:
                    return await ctx.send("That Hunting listing no longer exists.")
                if listing["seller"] == ctx.author.id:
                    return await ctx.send("You cannot buy your own listing.")
                profile_ids = sorted((ctx.author.id, listing["seller"]))
                balances = await conn.fetch(
                    'SELECT "user", money FROM profile WHERE "user"=ANY($1) ORDER BY "user" FOR UPDATE;',
                    profile_ids,
                )
                money_by_user = {row["user"]: row["money"] for row in balances}
                buyer_money = money_by_user.get(ctx.author.id, 0)
                if buyer_money < listing["price"]:
                    return await ctx.send("You cannot afford that item.")
                market_fee = math.ceil(listing["price"] * MARKET_FEE_RATE)
                seller_receives = listing["price"] - market_fee
                await conn.execute(
                    'UPDATE profile SET "money"="money"-$1 WHERE "user"=$2;',
                    listing["price"], ctx.author.id,
                )
                await conn.execute(
                    'UPDATE profile SET "money"="money"+$1 WHERE "user"=$2;',
                    seller_receives, listing["seller"],
                )
                await conn.execute(
                    "UPDATE hunt_items SET owner=$1 WHERE id=$2;",
                    ctx.author.id, listing["item_id"],
                )
                await conn.execute("DELETE FROM hunt_offers WHERE item_id=$1;", listing["item_id"])
                await conn.execute("DELETE FROM hunt_market WHERE id=$1;", listing_id)
        await ctx.send(
            f"You bought **{listing['name']}** for **${listing['price']:,}**. "
            f"The seller received **${seller_receives:,}** after the 5% market fee."
        )

    @hunt.command(name="offer", brief="Offer a Hunting item directly to another player.")
    @has_char()
    async def hunt_offer(self, ctx, item_id: int, buyer: discord.User, price: int = 0):
        if buyer.id == ctx.author.id:
            return await ctx.send("You cannot offer an item to yourself.")
        if not 0 <= price <= MAX_MARKET_PRICE:
            return await ctx.send(f"Price must be between 0 and {MAX_MARKET_PRICE:,}.")
        exists = await self.bot.pool.fetchval(
            'SELECT EXISTS(SELECT 1 FROM profile WHERE "user"=$1);', buyer.id
        )
        if not exists:
            return await ctx.send("That player does not have a BottyRPG character.")
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                item = await conn.fetchrow(
                    "SELECT * FROM hunt_items WHERE id=$1 AND owner=$2 FOR UPDATE;",
                    item_id, ctx.author.id,
                )
                if not item:
                    return await ctx.send("You don't own that Hunting item.")
                if await conn.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM hunt_market WHERE item_id=$1);", item_id
                ):
                    return await ctx.send("Unlist the item before offering it directly.")
                try:
                    offer_id = await conn.fetchval(
                        """INSERT INTO hunt_offers (item_id, seller, buyer, price)
                           VALUES ($1,$2,$3,$4) RETURNING id;""",
                        item_id, ctx.author.id, buyer.id, price,
                    )
                except UniqueViolationError:
                    return await ctx.send("There is already a pending offer for that item and player.")
        await ctx.send(
            f"Offer `#{offer_id}` sent to {buyer.mention}: **{item['name']}** for **${price:,}**. "
            f"They can accept with `{ctx.clean_prefix}hunt accept {offer_id}`."
        )

    @hunt.command(name="accept", brief="Accept a Hunting item offer.")
    @has_char()
    async def hunt_accept(self, ctx, offer_id: int):
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                offer = await conn.fetchrow(
                    """SELECT o.*, i.name, i.owner FROM hunt_offers o
                       JOIN hunt_items i ON i.id=o.item_id
                       WHERE o.id=$1 AND o.buyer=$2 AND i.owner=o.seller
                         AND NOT EXISTS (SELECT 1 FROM hunt_market m WHERE m.item_id=o.item_id)
                       FOR UPDATE OF o, i;""",
                    offer_id, ctx.author.id,
                )
                if not offer:
                    return await ctx.send("That offer is unavailable or is not for you.")
                profile_ids = sorted((ctx.author.id, offer["seller"]))
                balances = await conn.fetch(
                    'SELECT "user", money FROM profile WHERE "user"=ANY($1) ORDER BY "user" FOR UPDATE;',
                    profile_ids,
                )
                money_by_user = {row["user"]: row["money"] for row in balances}
                buyer_money = money_by_user.get(ctx.author.id, 0)
                if buyer_money < offer["price"]:
                    return await ctx.send("You cannot afford that offer.")
                market_fee = math.ceil(offer["price"] * MARKET_FEE_RATE)
                seller_receives = offer["price"] - market_fee
                await conn.execute(
                    'UPDATE profile SET "money"="money"-$1 WHERE "user"=$2;',
                    offer["price"], ctx.author.id,
                )
                await conn.execute(
                    'UPDATE profile SET "money"="money"+$1 WHERE "user"=$2;',
                    seller_receives, offer["seller"],
                )
                await conn.execute(
                    "UPDATE hunt_items SET owner=$1 WHERE id=$2;",
                    ctx.author.id, offer["item_id"],
                )
                await conn.execute("DELETE FROM hunt_offers WHERE item_id=$1;", offer["item_id"])
        await ctx.send(
            f"Accepted the offer. **{offer['name']}** is now yours. "
            f"The seller received **${seller_receives:,}** after the 5% market fee."
        )

    @hunt.command(name="canceloffer", brief="Cancel an offer you sent for a Hunting item.")
    @has_char()
    async def hunt_cancel_offer(self, ctx, offer_id: int):
        result = await self.bot.pool.execute(
            "DELETE FROM hunt_offers WHERE id=$1 AND seller=$2;",
            offer_id, ctx.author.id,
        )
        if result.endswith("0"):
            return await ctx.send("That offer does not belong to you or is no longer pending.")
        await ctx.send("Your Hunting item offer has been cancelled.")

    @hunt.command(name="decline", brief="Decline a Hunting item offer.")
    @has_char()
    async def hunt_decline(self, ctx, offer_id: int):
        result = await self.bot.pool.execute(
            "DELETE FROM hunt_offers WHERE id=$1 AND buyer=$2;",
            offer_id, ctx.author.id,
        )
        if result.endswith("0"):
            return await ctx.send("That offer is unavailable or is not for you.")
        await ctx.send("Offer declined.")

    @commands.group(name="godmonster", invoke_without_command=True,
                    brief="Create and manage your God's Hunting monster.")
    @is_god()
    async def godmonster(self, ctx):
        god = self.bot.gods[ctx.author.id]["name"]
        monster = next((m for m in load_god_monsters() if m["god"].casefold() == god.casefold()), None)
        if not monster:
            return await ctx.send(
                f"**{god}** has no God Monster yet. Create one with "
                f"`{ctx.clean_prefix}godmonster create <name> <hp> <attack> <defense> [description]`."
            )
        rewards = "\n".join(
            f"• {r['name']} — value ${r['value']:,}, drop chance {r['chance']:g}%"
            for r in monster["rewards"]
        ) or "No rewards configured yet."
        await ctx.send(
            f"**{god}'s God Monster: {monster['name']}**\n"
            f"HP {monster['hp']} · Attack {monster['attack']} · Defense {monster['defense']}\n"
            f"Status: {'Enabled' if monster['enabled'] else 'Disabled'}\n"
            f"{monster['description']}\n**Rewards**\n{rewards}"
        )

    @godmonster.command(name="create", brief="Create your God's one God Monster.")
    @is_god()
    async def godmonster_create(self, ctx, name: str, hp: int, attack: int, defense: int, *, description: str = ""):
        god = self.bot.gods[ctx.author.id]["name"]
        monsters = load_god_monsters()
        if any(m["god"].casefold() == god.casefold() for m in monsters):
            return await ctx.send("Your God already has a monster. Use `godmonster edit` instead.")
        if not 1 <= len(name) <= 80 or not MIN_GOD_MONSTER_HP <= hp <= 1_000_000 or not MIN_GOD_MONSTER_ATTACK <= attack <= 100_000 or not MIN_GOD_MONSTER_DEFENSE <= defense <= 100_000:
            return await ctx.send(
                f"Invalid values. Name 1-80 chars, HP {MIN_GOD_MONSTER_HP:,}-1,000,000, "
                f"attack {MIN_GOD_MONSTER_ATTACK:,}-100,000, defense "
                f"{MIN_GOD_MONSTER_DEFENSE:,}-100,000."
            )
        description = clean_quoted_text(description)
        monsters.append({
            "god": god, "name": name, "description": description[:500],
            "hp": hp, "attack": attack, "defense": defense,
            "enabled": False, "rewards": [],
        })
        save_god_monsters(monsters)
        await ctx.send(
            f"Created **{name}** for **{god}**. Add at least one reward with "
            f"`{ctx.clean_prefix}godmonster reward add <value> <chance> <name>`, then enable it."
        )

    @godmonster.command(name="edit", brief="Edit your God's God Monster.")
    @is_god()
    async def godmonster_edit(self, ctx, hp: int, attack: int, defense: int, *, name: str = None):
        god = self.bot.gods[ctx.author.id]["name"]
        monsters = load_god_monsters()
        monster = next((m for m in monsters if m["god"].casefold() == god.casefold()), None)
        if not monster:
            return await ctx.send("Create your God Monster first.")
        if not MIN_GOD_MONSTER_HP <= hp <= 1_000_000 or not MIN_GOD_MONSTER_ATTACK <= attack <= 100_000 or not MIN_GOD_MONSTER_DEFENSE <= defense <= 100_000:
            return await ctx.send(
                f"Invalid stats. HP {MIN_GOD_MONSTER_HP:,}-1,000,000, "
                f"attack {MIN_GOD_MONSTER_ATTACK:,}-100,000, defense "
                f"{MIN_GOD_MONSTER_DEFENSE:,}-100,000."
            )
        monster.update({"hp": hp, "attack": attack, "defense": defense})
        if name:
            monster["name"] = name[:80]
        save_god_monsters(monsters)
        await ctx.send(f"Updated **{monster['name']}**.")

    @godmonster.group(name="reward", invoke_without_command=True)
    @is_god()
    async def godmonster_reward(self, ctx):
        await ctx.send(
            f"Use `{ctx.clean_prefix}godmonster reward add <value> <chance> <name>` "
            f"or `{ctx.clean_prefix}godmonster reward remove <name>`."
        )

    @godmonster_reward.command(name="add")
    @is_god()
    async def godmonster_reward_add(self, ctx, value: int, chance: float, *, name: str):
        god = self.bot.gods[ctx.author.id]["name"]
        name = clean_quoted_text(name)
        if not 1 <= value <= MAX_GOD_REWARD_VALUE or not 0 < chance <= 100 or not 1 <= len(name) <= 100:
            return await ctx.send(
                f"Value must be 1-{MAX_GOD_REWARD_VALUE:,}; chance must be above 0 "
                "and at most 100%; name 1-100 characters."
            )
        monsters = load_god_monsters()
        monster = next((m for m in monsters if m["god"].casefold() == god.casefold()), None)
        if not monster:
            return await ctx.send("Create your God Monster first.")
        if any(r["name"].casefold() == name.casefold() for r in monster["rewards"]):
            return await ctx.send("That reward already exists.")
        if len(monster["rewards"]) >= 50:
            return await ctx.send("A God Monster can have at most 50 reward types.")
        monster["rewards"].append({"name": name, "value": value, "chance": chance})
        save_god_monsters(monsters)
        await ctx.send(f"Added **{name}** to {god}'s God Monster rewards.")

    @godmonster_reward.command(name="remove")
    @is_god()
    async def godmonster_reward_remove(self, ctx, *, name: str):
        god = self.bot.gods[ctx.author.id]["name"]
        name = clean_quoted_text(name)
        monsters = load_god_monsters()
        monster = next((m for m in monsters if m["god"].casefold() == god.casefold()), None)
        if not monster:
            return await ctx.send("Create your God Monster first.")
        before = len(monster["rewards"])
        monster["rewards"] = [r for r in monster["rewards"] if r["name"].casefold() != name.casefold()]
        if len(monster["rewards"]) == before:
            return await ctx.send("That reward was not found.")
        if not monster["rewards"]:
            monster["enabled"] = False
        save_god_monsters(monsters)
        await ctx.send(f"Removed **{name}**. The monster was disabled if it no longer has rewards.")

    @godmonster.command(name="enable", brief="Enable your God Monster for Hunting encounters.")
    @is_god()
    async def godmonster_enable(self, ctx):
        god = self.bot.gods[ctx.author.id]["name"]
        monsters = load_god_monsters()
        monster = next((m for m in monsters if m["god"].casefold() == god.casefold()), None)
        if not monster:
            return await ctx.send("Create your God Monster first.")
        if not monster["rewards"]:
            return await ctx.send("Add at least one reward before enabling your God Monster.")
        monster["enabled"] = True
        save_god_monsters(monsters)
        await ctx.send(f"**{monster['name']}** is now eligible for God Monster encounters.")

    @godmonster.command(name="disable", brief="Disable your God Monster.")
    @is_god()
    async def godmonster_disable(self, ctx):
        god = self.bot.gods[ctx.author.id]["name"]
        monsters = load_god_monsters()
        monster = next((m for m in monsters if m["god"].casefold() == god.casefold()), None)
        if not monster:
            return await ctx.send("You don't have a God Monster.")
        monster["enabled"] = False
        save_god_monsters(monsters)
        await ctx.send(f"**{monster['name']}** has been disabled and will no longer appear in hunts.")


async def setup(bot: Bot):
    await bot.add_cog(Hunting(bot))
