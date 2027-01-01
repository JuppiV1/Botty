"""Cooperative community Trials, separate from BottyRPG's original raids."""
import asyncio
import random

import discord
from discord.ext import commands

SHOP = {
    "time": {"price": 25, "column": "time_booster", "label": "Time Booster"},
    "luck": {"price": 20, "column": "luck_booster", "label": "Luck Booster"},
    "money": {"price": 25, "column": "money_booster", "label": "Money Booster"},
}
MAX_ROUNDS = 20
ROUND_DELAY = 5


def calculate_player_damage(attack: float, defense: float, level: int, rng=random) -> int:
    """Scale Trial damage from real equipped RPG stats and character level."""
    base = 50 + max(0, attack) * 25 + max(0, defense) * 3 + max(0, level) * 2
    return max(1, int(base * rng.uniform(0.9, 1.1)))


def resolve_trial_round(hp: int, damage_by_player: dict[int, int]) -> int:
    return max(0, hp - sum(damage_by_player.values()))


def build_final_contributions(total_damage: dict[int, int], won: bool) -> str:
    """Build a Discord-safe results field for the 15 highest contributors."""
    lines = []
    for user_id, damage in sorted(total_damage.items(), key=lambda pair: pair[1], reverse=True)[:15]:
        line = f"<@{user_id}> — **{damage:,}** damage"
        if won:
            line += f" · **{max(1, min(100, 5 + damage // 500))}** medals"
        lines.append(line)
    value = "\n".join(lines) or "No contributions recorded."
    return value[:1024]



class TrialJoinView(discord.ui.View):
    """Persistent-through-signup button; deadline is controlled by the Trial task."""

    def __init__(self, cog, trial_id):
        super().__init__(timeout=None)
        self.cog = cog
        self.trial_id = trial_id

    @discord.ui.button(label="Join Trial", style=discord.ButtonStyle.success, emoji="⚔️")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.trial_id != self.cog.active_trial_id or not self.cog.signup_open:
            return await interaction.response.send_message("This Trial is no longer accepting players.", ephemeral=True)
        profile = await self.cog.bot.pool.fetchrow(
            'SELECT "user" FROM profile WHERE "user"=$1;', interaction.user.id
        )
        if profile is None:
            return await interaction.response.send_message(
                "You need a BottyRPG character to join a Trial.", ephemeral=True
            )
        async with self.cog._participant_lock:
            if not self.cog.signup_open or self.trial_id != self.cog.active_trial_id:
                return await interaction.response.send_message("Signup has closed.", ephemeral=True)
            async with self.cog.bot.pool.acquire() as conn:
                await conn.execute(
                    "INSERT INTO botty_raid_participants (raid_id, user_id) VALUES ($1, $2) "
                    "ON CONFLICT (raid_id, user_id) DO NOTHING;",
                    self.trial_id, interaction.user.id,
                )
        await interaction.response.send_message("You're registered for the Trial. Get ready! ⚔️", ephemeral=True)


class CommunityRaids(commands.Cog):
    """Community Trials with fixed signup, bounded rounds and persistent medals."""

    def __init__(self, bot):
        self.bot = bot
        self.active_trial_id = None
        self.trial_task = None
        self.signup_open = False
        self._spawn_lock = asyncio.Lock()
        self._participant_lock = asyncio.Lock()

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
                    status TEXT NOT NULL DEFAULT 'unknown',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS botty_raid_participants (
                    raid_id BIGINT NOT NULL REFERENCES botty_raid_history(id) ON DELETE CASCADE,
                    user_id BIGINT NOT NULL,
                    damage BIGINT NOT NULL DEFAULT 0,
                    PRIMARY KEY (raid_id, user_id)
                );
            """)
            await conn.execute(\"\"\"
                ALTER TABLE botty_raid_history
                ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'unknown';
                UPDATE botty_raid_history SET status='won' WHERE won=TRUE AND status='unknown';
                UPDATE botty_raid_history SET status='interrupted'
                WHERE status IN ('signup', 'battle');
            \"\"\")

    async def cog_unload(self):
        if self.trial_task and not self.trial_task.done():
            self.trial_task.cancel()

    @commands.command(name="trialspawn", help='Owner only: open a timed Trial. Quote multi-word names. Usage: btrialspawn "Ancient Dragon" <hp> [signup_minutes] (1–30 minutes; default 5).')
    @commands.is_owner()
    async def trial_spawn(self, ctx, boss_name: str, hp: int, signup_minutes: int = 5):
        """Owner only: spawn a Trial. Usage: btrialspawn <name> <hp> [signup_minutes]."""
        boss_name = boss_name[:80]
        if hp <= 0 or not 1 <= signup_minutes <= 30:
            return await ctx.send("HP must be positive and signup must be between 1 and 30 minutes.")
        async with self._spawn_lock:
            if self.active_trial_id is not None:
                return await ctx.send("A Trial is already running.")
            async with self.bot.pool.acquire() as conn:
                trial_id = await conn.fetchval(
                    "INSERT INTO botty_raid_history (guild_id, channel_id, boss_name, max_hp, won, status) "
                    "VALUES ($1, $2, $3, $4, FALSE, 'signup') RETURNING id;",
                    ctx.guild.id if ctx.guild else 0, ctx.channel.id, boss_name, hp,
                )
            self.active_trial_id = trial_id
            self.signup_open = True
            view = TrialJoinView(self, trial_id)
            embed = discord.Embed(
                title=f"🌀 Trial: {boss_name}",
                description=(
                    f"**Boss HP:** {hp:,}\n**Signup closes in:** {signup_minutes} minute(s)\n\n"
                    "Press **Join Trial** to register. A BottyRPG character is required."
                ),
                colour=discord.Colour.dark_purple(),
            )
            try:
                message = await ctx.send(embed=embed, view=view)
            except Exception:
                self.signup_open = False
                self.active_trial_id = None
                self.trial_task = None
                async with self.bot.pool.acquire() as conn:
                    await conn.execute(
                        "UPDATE botty_raid_history SET status='interrupted' WHERE id=$1;", trial_id
                    )
                raise
            self.trial_task = asyncio.create_task(
                self._run_trial(ctx, trial_id, boss_name, hp, signup_minutes, view, message)
            )

    async def _edit_trial_message(self, message, **kwargs):
        """Message delivery is best-effort; a deleted message must not cancel combat."""
        try:
            await message.edit(**kwargs)
            return True
        except discord.HTTPException as error:
            print(f"Trial message edit failed; continuing battle: {error}")
            return False

    async def _load_combat_stats(self, user_id):
        async with self.bot.pool.acquire() as conn:
            profile = await conn.fetchrow(
                'SELECT xp, "class", race FROM profile WHERE "user"=$1;', user_id
            )
            if profile is None:
                return 1, 1.0, 0.0
            items = await self.bot.get_equipped_items_for(user_id, conn=conn)
            attack, defense = await self.bot.get_damage_armor_for(
                user_id, items=items, classes=profile["class"], race=profile["race"], conn=conn
            )
        from bottyrpg.utils.misc import xptolevel
        level = int(xptolevel(profile["xp"] or 0))
        return level, float(attack), float(defense)

    async def _run_trial(self, ctx, trial_id, boss_name, max_hp, signup_minutes, view, message):
        try:
            # A fixed deadline: button presses never restart or extend this wait.
            await asyncio.sleep(signup_minutes * 60)
            async with self._participant_lock:
                self.signup_open = False
                view.stop()
                for child in view.children:
                    child.disabled = True
                await self.bot.pool.execute(
                    "UPDATE botty_raid_history SET status='battle' WHERE id=$1;", trial_id
                )
                participants = await self.bot.pool.fetch(
                    "SELECT user_id FROM botty_raid_participants WHERE raid_id=$1 ORDER BY user_id;",
                    trial_id,
                )
            if not participants:
                embed = discord.Embed(
                    title=f"Trial closed: {boss_name}",
                    description="Nobody joined. The Trial has ended without rewards.",
                    colour=discord.Colour.dark_grey(),
                )
                await self._edit_trial_message(message, embed=embed, view=view)
                async with self.bot.pool.acquire() as conn:
                    await conn.execute(
                        "UPDATE botty_raid_history SET status='no_participants' WHERE id=$1;", trial_id
                    )
                return

            user_ids = [row["user_id"] for row in participants]
            stats = {}
            for user_id in user_ids:
                stats[user_id] = await self._load_combat_stats(user_id)

            remaining = max_hp
            total_damage = {user_id: 0 for user_id in user_ids}
            rounds_used = 0
            for round_number in range(1, MAX_ROUNDS + 1):
                rounds_used = round_number
                round_damage = {}
                for user_id, (level, attack, defense) in stats.items():
                    damage = calculate_player_damage(attack, defense, level)
                    round_damage[user_id] = damage
                    total_damage[user_id] += damage
                dealt = sum(round_damage.values())
                remaining = resolve_trial_round(remaining, round_damage)
                leaders = sorted(total_damage.items(), key=lambda pair: pair[1], reverse=True)[:8]
                embed = discord.Embed(
                    title=f"⚔️ Trial Battle — {boss_name}",
                    description=(
                        f"**Round:** {round_number}/{MAX_ROUNDS}\n"
                        f"**Party damage:** {dealt:,}\n"
                        f"**Boss HP:** {remaining:,} / {max_hp:,}"
                    ),
                    colour=discord.Colour.orange(),
                )
                embed.add_field(
                    name="Top contributors",
                    value="\n".join(f"<@{uid}> — {dmg:,} damage" for uid, dmg in leaders),
                    inline=False,
                )
                await self._edit_trial_message(message, embed=embed, view=view)
                if remaining <= 0:
                    break
                if round_number < MAX_ROUNDS:
                    await asyncio.sleep(ROUND_DELAY)

            won = remaining <= 0
            async with self.bot.pool.acquire() as conn:
                async with conn.transaction():
                    for user_id, damage in total_damage.items():
                        await conn.execute(
                            "UPDATE botty_raid_participants SET damage=$1 WHERE raid_id=$2 AND user_id=$3;",
                            damage, trial_id, user_id,
                        )
                        if won:
                            reward = max(1, min(100, 5 + damage // 500))
                            await conn.execute(
                                "INSERT INTO botty_raid_medals (user_id, medals) VALUES ($1, $2) "
                                "ON CONFLICT (user_id) DO UPDATE SET medals = "
                                "botty_raid_medals.medals + EXCLUDED.medals;",
                                user_id, reward,
                            )
                    await conn.execute(
                        "UPDATE botty_raid_history SET won=$1, status=$2 WHERE id=$3;",
                        won, "won" if won else "lost", trial_id
                    )

            title = f"🏆 Trial Cleared: {boss_name}" if won else f"💀 Trial Failed: {boss_name}"
            summary = (
                f"The party defeated the boss in **{rounds_used}/{MAX_ROUNDS} rounds**. "
                "Trial medals have been awarded based on damage."
                if won else
                f"The boss survived **{MAX_ROUNDS} rounds** with **{remaining:,} HP** left. "
                "No victory medals were awarded."
            )
            result = discord.Embed(title=title, description=summary, colour=discord.Colour.gold() if won else discord.Colour.dark_red())
            result.add_field(
                name="Final contributions",
                value=build_final_contributions(total_damage, won),
                inline=False,
            )
            await self._edit_trial_message(message, embed=result, view=view)
        except asyncio.CancelledError:
            try:
                await self.bot.pool.execute(
                    "UPDATE botty_raid_history SET status='interrupted' WHERE id=$1 "
                    "AND status IN ('signup', 'battle');", trial_id
                )
            except Exception:
                pass
            raise
        except Exception:
            import traceback
            traceback.print_exc()
            try:
                await self.bot.pool.execute(
                    "UPDATE botty_raid_history SET status='interrupted' WHERE id=$1 "
                    "AND status IN ('signup', 'battle');", trial_id
                )
            except Exception:
                traceback.print_exc()
            await ctx.send("The Trial encountered an error. Check the Botty console.")
        finally:
            self.signup_open = False
            self.active_trial_id = None
            self.trial_task = None

    @commands.command(name="trialmedals", help="Show your current Trial medal balance.")
    async def trial_medals(self, ctx):
        """Show your Trial medal balance."""
        medals = await self.bot.pool.fetchval(
            "SELECT medals FROM botty_raid_medals WHERE user_id=$1;", ctx.author.id
        ) or 0
        await ctx.send(f"🏅 {ctx.author.mention}, you have **{medals:,} Trial medals**.")

    @commands.command(name="trialshop", help="Browse boosters available in the Trial medal shop.")
    async def trial_shop(self, ctx):
        """Browse the Trial medal shop."""
        embed = discord.Embed(title="🏅 Trial Shop", colour=discord.Colour.gold())
        embed.description = "\n".join(
            f"**{item['label']}** — {item['price']} medals · {ctx.clean_prefix}trialbuy {key}"
            for key, item in SHOP.items()
        )
        balance = await self.bot.pool.fetchval(
            "SELECT medals FROM botty_raid_medals WHERE user_id=$1;", ctx.author.id
        ) or 0
        embed.set_footer(text=f"Your balance: {balance} medals")
        await ctx.send(embed=embed)

    @commands.command(name="trialbuy", help="Spend Trial medals on boosters. Usage: btrialbuy <time|luck|money> [amount].")
    async def trial_buy(self, ctx, item: str, amount: int = 1):
        """Buy boosters with Trial medals. Usage: btrialbuy <time|luck|money> [amount]."""
        item = item.lower()
        if item not in SHOP or not 1 <= amount <= 100:
            return await ctx.send("Choose time, luck, or money, and an amount from 1 to 100.")
        offer = SHOP[item]
        cost = offer["price"] * amount
        profile_exists = await self.bot.pool.fetchval(
            'SELECT 1 FROM profile WHERE "user"=$1;', ctx.author.id
        )
        if not profile_exists:
            return await ctx.send("You need a BottyRPG character to use the Trial shop.")
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "UPDATE botty_raid_medals SET medals=medals-$1 "
                    "WHERE user_id=$2 AND medals >= $1 RETURNING medals;",
                    cost, ctx.author.id,
                )
                if row is None:
                    return await ctx.send(f"You need **{cost}** Trial medals for that purchase.")
                await conn.execute(
                    f'UPDATE profile SET "{offer["column"]}"="{offer["column"]}"+$1 WHERE "user"=$2;',
                    amount, ctx.author.id,
                )
        await ctx.send(f"Purchased **{amount}x {offer['label']}** for **{cost}** Trial medals.")


async def setup(bot):
    await bot.add_cog(CommunityRaids(bot))
