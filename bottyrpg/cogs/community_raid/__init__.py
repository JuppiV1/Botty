"""Community raid bosses and a persistent raid-medal shop for Botty."""
import asyncio
import random

import discord
from discord.ext import commands

SHOP = {
    "time": {"price": 25, "column": "time_booster", "label": "Time Booster"},
    "luck": {"price": 20, "column": "luck_booster", "label": "Luck Booster"},
    "money": {"price": 25, "column": "money_booster", "label": "Money Booster"},
}


class RaidJoinView(discord.ui.View):
    def __init__(self, cog, raid_id, timeout):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.raid_id = raid_id

    @discord.ui.button(label="Join raid", style=discord.ButtonStyle.success, emoji="⚔️")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        profile = await self.cog.bot.pool.fetchrow(
            'SELECT "user" FROM profile WHERE "user"=$1;', interaction.user.id
        )
        if profile is None:
            return await interaction.response.send_message(
                "You need a BottyRPG character before joining a raid.", ephemeral=True
            )
        if self.raid_id != self.cog.active_raid_id:
            return await interaction.response.send_message(
                "This raid is no longer accepting players.", ephemeral=True
            )
        async with self.cog.bot.pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO botty_raid_participants (raid_id, user_id) VALUES ($1, $2) "
                "ON CONFLICT (raid_id, user_id) DO NOTHING;",
                self.raid_id, interaction.user.id,
            )
        await interaction.response.send_message("You're in! Get ready to fight. ⚔️", ephemeral=True)


class CommunityRaids(commands.Cog):
    """Cooperative community raids with persistent raid medals."""

    def __init__(self, bot):
        self.bot = bot
        self.active_raid_id = None
        self.raid_task = None
        self._spawn_lock = asyncio.Lock()

    async def cog_load(self):
        async with self.bot.pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS botty_raid_medals (
                    user_id BIGINT PRIMARY KEY,
                    medals BIGINT NOT NULL DEFAULT 0 CHECK (medals >= 0)
                );
                CREATE TABLE IF NOT EXISTS botty_raid_history (
                    id BIGSERIAL PRIMARY KEY,
                    guild_id BIGINT NOT NULL,
                    channel_id BIGINT NOT NULL,
                    boss_name TEXT NOT NULL,
                    max_hp BIGINT NOT NULL,
                    won BOOLEAN NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS botty_raid_participants (
                    raid_id BIGINT NOT NULL REFERENCES botty_raid_history(id) ON DELETE CASCADE,
                    user_id BIGINT NOT NULL,
                    damage BIGINT NOT NULL DEFAULT 0,
                    PRIMARY KEY (raid_id, user_id)
                );
            """)

    async def cog_unload(self):
        if self.raid_task and not self.raid_task.done():
            self.raid_task.cancel()

    @commands.command(name="raidspawn")
    @commands.is_owner()
    async def raid_spawn(self, ctx, boss_name: str, hp: int, signup_minutes: int = 5):
        """Owner only: spawn a shared boss. Usage: braidspawn <name> <hp> [signup_minutes]."""
        if hp <= 0 or not 1 <= signup_minutes <= 30:
            return await ctx.send("HP must be positive and signup must be between 1 and 30 minutes.")
        async with self._spawn_lock:
            if self.active_raid_id is not None:
                return await ctx.send("A community raid is already running.")
            async with self.bot.pool.acquire() as conn:
                raid_id = await conn.fetchval(
                    "INSERT INTO botty_raid_history (guild_id, channel_id, boss_name, max_hp, won) "
                    "VALUES ($1, $2, $3, $4, FALSE) RETURNING id;",
                    ctx.guild.id if ctx.guild else 0, ctx.channel.id, boss_name[:80], hp,
                )
            self.active_raid_id = raid_id
            view = RaidJoinView(self, raid_id, signup_minutes * 60)
            embed = discord.Embed(
                title=f"🐉 {boss_name} has appeared!",
                description=(
                    f"**Boss HP:** {hp:,}\n"
                    f"**Signup:** {signup_minutes} minute(s)\n\n"
                    "Press **Join raid** to fight together. You need a BottyRPG character."
                ),
                colour=discord.Colour.dark_red(),
            )
            message = await ctx.send(embed=embed, view=view)
            self.raid_task = asyncio.create_task(
                self._run_raid(ctx, raid_id, boss_name[:80], hp, view, message)
            )
            await ctx.send("Raid created. I'll start the battle when signup closes.")

    async def _run_raid(self, ctx, raid_id, boss_name, hp, view, message):
        try:
            await view.wait()
            view.stop()
            participants = await self.bot.pool.fetch(
                "SELECT user_id FROM botty_raid_participants WHERE raid_id=$1 ORDER BY user_id;",
                raid_id,
            )
            if not participants:
                await ctx.send(f"No one joined **{boss_name}**. The raid has ended with no rewards.")
                return
            user_ids = [row["user_id"] for row in participants]
            await ctx.send(f"⚔️ **{len(user_ids)}** raider(s) entered the battle against **{boss_name}**!")
            remaining = hp
            total_damage = {user_id: 0 for user_id in user_ids}
            while remaining > 0:
                round_damage = {}
                for user_id in user_ids:
                    damage = random.randint(100, 300)
                    round_damage[user_id] = damage
                    total_damage[user_id] += damage
                dealt = sum(round_damage.values())
                remaining = max(0, remaining - dealt)
                embed = discord.Embed(
                    title=f"⚔️ Raid battle — {boss_name}",
                    description=f"Raid damage: **{dealt:,}**\nBoss HP remaining: **{remaining:,} / {hp:,}**",
                    colour=discord.Colour.orange(),
                )
                leaders = sorted(round_damage.items(), key=lambda item: item[1], reverse=True)[:5]
                embed.add_field(
                    name="Round damage",
                    value="\n".join(f"<@{uid}> — {dmg:,}" for uid, dmg in leaders),
                    inline=False,
                )
                await ctx.send(embed=embed)
                if remaining:
                    await asyncio.sleep(5)
            async with self.bot.pool.acquire() as conn:
                async with conn.transaction():
                    for user_id, damage in total_damage.items():
                        reward = 10 + damage // 1000
                        await conn.execute(
                            "INSERT INTO botty_raid_medals (user_id, medals) VALUES ($1, $2) "
                            "ON CONFLICT (user_id) DO UPDATE SET medals = botty_raid_medals.medals + EXCLUDED.medals;",
                            user_id, reward,
                        )
                        await conn.execute(
                            "UPDATE botty_raid_participants SET damage=$1 WHERE raid_id=$2 AND user_id=$3;",
                            damage, raid_id, user_id,
                        )
                    await conn.execute(
                        "UPDATE botty_raid_history SET won=TRUE WHERE id=$1;", raid_id
                    )
            result = discord.Embed(
                title=f"🏆 {boss_name} defeated!",
                description=f"The party dealt **{hp:,}** damage. Raid medals have been paid to all participants.",
                colour=discord.Colour.gold(),
            )
            result.add_field(
                name="Damage & rewards",
                value="\n".join(
                    f"<@{uid}> — **{damage:,}** damage · **{10 + damage // 1000}** medals"
                    for uid, damage in sorted(total_damage.items(), key=lambda item: item[1], reverse=True)
                ),
                inline=False,
            )
            await ctx.send(embed=result)
        except asyncio.CancelledError:
            raise
        except Exception:
            import traceback
            traceback.print_exc()
            await ctx.send("The raid encountered an error. Check the Botty console.")
        finally:
            self.active_raid_id = None
            self.raid_task = None

    @commands.command(name="raidmedals")
    async def raid_medals(self, ctx):
        """Show your raid medal balance."""
        medals = await self.bot.pool.fetchval(
            "SELECT medals FROM botty_raid_medals WHERE user_id=$1;", ctx.author.id
        ) or 0
        await ctx.send(f"🏅 {ctx.author.mention}, you have **{medals:,} raid medals**.")

    @commands.command(name="raidshop")
    async def raid_shop(self, ctx):
        """View items available for raid medals."""
        embed = discord.Embed(title="🏅 Raid Shop", colour=discord.Colour.gold())
        embed.description = "\n".join(
            f"**{item['label']}** — {item['price']} medals · {ctx.clean_prefix}raidbuy {key}"
            for key, item in SHOP.items()
        )
        balance = await self.bot.pool.fetchval(
            "SELECT medals FROM botty_raid_medals WHERE user_id=$1;", ctx.author.id
        ) or 0
        embed.set_footer(text=f"Your balance: {balance} medals")
        await ctx.send(embed=embed)

    @commands.command(name="raidbuy")
    async def raid_buy(self, ctx, item: str, amount: int = 1):
        """Buy boosters with raid medals. Usage: braidbuy <time|luck|money> [amount]."""
        item = item.lower()
        if item not in SHOP or not 1 <= amount <= 100:
            return await ctx.send("Choose time, luck, or money, and an amount from 1 to 100.")
        offer = SHOP[item]
        cost = offer["price"] * amount
        profile_exists = await self.bot.pool.fetchval(
            'SELECT 1 FROM profile WHERE "user"=$1;', ctx.author.id
        )
        if not profile_exists:
            return await ctx.send("You need a BottyRPG character to use the raid shop.")
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "UPDATE botty_raid_medals SET medals=medals-$1 "
                    "WHERE user_id=$2 AND medals >= $1 RETURNING medals;",
                    cost, ctx.author.id,
                )
                if row is None:
                    return await ctx.send(f"You need **{cost}** raid medals for that purchase.")
                updated = await conn.execute(
                    f'UPDATE profile SET "{offer["column"]}"="{offer["column"]}"+$1 WHERE "user"=$2;',
                    amount, ctx.author.id,
                )
        await ctx.send(f"Purchased **{amount}x {offer['label']}** for **{cost}** raid medals.")


async def setup(bot):
    await bot.add_cog(CommunityRaids(bot))
