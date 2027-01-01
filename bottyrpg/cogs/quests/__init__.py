"""Personal, rank-based BottyRPG quests with verified adventure progress."""
import random
from datetime import timedelta
import discord
from discord.ext import commands

RANKS = (
    ("F", 40.0, 1, 1, 1), ("E", 25.0, 2, 2, 1),
    ("D", 15.0, 3, 3, 1), ("C", 9.0, 5, 5, 2),
    ("B", 5.0, 8, 8, 2), ("A", 3.0, 12, 12, 2),
    ("S", 1.5, 16, 16, 2), ("SS", 0.8, 20, 20, 3),
    ("SSS", 0.5, 25, 25, 3), ("Z", 0.2, 30, 30, 3),
)
RANK_DATA = {row[0]: row for row in RANKS}
QUEST_NAMES = ("The Road of the Tested", "A Contract Written in Steel",
               "The Long March", "Echoes of the Forgotten",
               "The Guildless Challenge", "A Trial Worth Remembering")
DRAW_COOLDOWN = timedelta(hours=24)
RANK_EMOJI = {"F":"⚪","E":"🟢","D":"🔵","C":"🟣","B":"🟠",
              "A":"🔴","S":"🌟","SS":"💎","SSS":"👑","Z":"☄️"}


class Quests(commands.Cog, name="Quests"):
    """Individual quests; only successful, completed adventures advance them."""
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        await self.bot.pool.execute("""
            CREATE TABLE IF NOT EXISTS botty_player_quests (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES profile("user") ON DELETE CASCADE,
                rank VARCHAR(3) NOT NULL,
                title VARCHAR(100) NOT NULL,
                min_level INTEGER NOT NULL CHECK (min_level BETWEEN 1 AND 30),
                min_difficulty INTEGER NOT NULL CHECK (min_difficulty BETWEEN 1 AND 30),
                target_count INTEGER NOT NULL CHECK (target_count BETWEEN 1 AND 3),
                progress INTEGER NOT NULL DEFAULT 0 CHECK (progress >= 0),
                reward_gold BIGINT NOT NULL CHECK (reward_gold >= 0),
                reward_xp BIGINT NOT NULL CHECK (reward_xp >= 0),
                status VARCHAR(12) NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'completed', 'abandoned')),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                completed_at TIMESTAMPTZ
            );
            CREATE INDEX IF NOT EXISTS botty_player_quests_active_idx
                ON botty_player_quests(user_id, created_at DESC) WHERE status='active';
            CREATE TABLE IF NOT EXISTS botty_player_quest_draws (
                user_id BIGINT PRIMARY KEY REFERENCES profile("user") ON DELETE CASCADE,
                last_draw_at TIMESTAMPTZ NOT NULL
            );
        """)

    @staticmethod
    async def _has_quest_capacity(conn, user_id):
        active = await conn.fetchval(
            "SELECT COUNT(*) FROM botty_player_quests WHERE user_id=$1 AND status='active';",
            user_id,
        )
        return active < 2

    @staticmethod
    def _rewards(rank, difficulty, count):
        multiplier = list(RANK_DATA).index(rank) + 1
        return (difficulty * count * (15 + 5 * multiplier),
                difficulty * count * (100 + 50 * multiplier))

    @commands.hybrid_command(name="quest", description="Draw a personal random BottyRPG quest.")
    async def quest(self, ctx):
        if not getattr(self.bot, "bottyrpg_ready", False):
            return await ctx.send("BottyRPG is unavailable right now.")
        profile = await self.bot.pool.fetchrow('SELECT xp FROM profile WHERE "user"=$1;', ctx.author.id)
        if profile is None:
            return await ctx.send("Create a BottyRPG character first.")
        from bottyrpg.utils.misc import xptolevel
        level = int(xptolevel(profile["xp"] or 0))
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                await conn.fetchrow('SELECT "user" FROM profile WHERE "user"=$1 FOR UPDATE;', ctx.author.id)
                last_draw = await conn.fetchval(
                    "SELECT last_draw_at FROM botty_player_quest_draws WHERE user_id=$1 FOR UPDATE;",
                    ctx.author.id,
                )
                if last_draw is not None:
                    remaining = DRAW_COOLDOWN - (discord.utils.utcnow() - last_draw)
                    if remaining.total_seconds() > 0:
                        hours, remainder = divmod(int(remaining.total_seconds()), 3600)
                        minutes = remainder // 60
                        return await ctx.send(
                            f"You can draw another quest in **{hours}h {minutes}m**. "
                            "Abandoning a quest does not reset this cooldown."
                        )
                if not await self._has_quest_capacity(conn, ctx.author.id):
                    return await ctx.send("You already have 2 active quests. Complete or abandon one first.")
                eligible = [row for row in RANKS if row[2] <= level]
                if not eligible:
                    return await ctx.send("Your character isn't eligible for a quest yet.")
                rank = random.choices([r[0] for r in eligible], weights=[r[1] for r in eligible], k=1)[0]
                _, _, required_level, difficulty, max_count = RANK_DATA[rank]
                count = random.randint(1, max_count)
                gold, xp = self._rewards(rank, difficulty, count)
                title = random.choice(QUEST_NAMES)
                quest_id = await conn.fetchval("""
                    INSERT INTO botty_player_quests
                        (user_id, rank, title, min_level, min_difficulty, target_count, reward_gold, reward_xp)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8) RETURNING id;
                """, ctx.author.id, rank, title, required_level, difficulty, count, gold, xp)
                await conn.execute("""
                    INSERT INTO botty_player_quest_draws (user_id, last_draw_at)
                    VALUES ($1, NOW())
                    ON CONFLICT (user_id) DO UPDATE SET last_draw_at=EXCLUDED.last_draw_at;
                """, ctx.author.id)
        await ctx.send(
            f"{RANK_EMOJI[rank]} **{rank}-Rank Quest #{quest_id}: {title}**\n"
            f"Complete **{count}** successful adventure(s) at difficulty **{difficulty}+** "
            f"(character level **{required_level}+**).\nProgress: **0/{count}**\n"
            f"Reward: **{gold:,} gold** and **{xp:,} XP**\n"
            f"Base rank weight: **{RANK_DATA[rank][1]:g}%**. Higher ranks unlock as your level rises."
        )

    @commands.hybrid_command(name="quests", description="View your active personal quests.")
    async def quests(self, ctx):
        rows = await self.bot.pool.fetch("""
            SELECT id, rank, title, min_level, min_difficulty, target_count,
                   progress, reward_gold, reward_xp
            FROM botty_player_quests WHERE user_id=$1 AND status='active'
            ORDER BY created_at, id;
        """, ctx.author.id)
        if not rows:
            return await ctx.send("You have no active quests. Use bquest to draw one.")
        embed = discord.Embed(title=f"{ctx.author.display_name}'s Active Quests", color=0x5865F2)
        for row in rows:
            rank = row["rank"]
            embed.add_field(
                name=f"{RANK_EMOJI.get(rank, '📜')} {rank}-Rank • #{row['id']} — {row['title']}",
                value=(f"Successful adventures: **{row['progress']}/{row['target_count']}** "
                       f"at difficulty **{row['min_difficulty']}+**\n"
                       f"Level required: **{row['min_level']}+** • "
                       f"Reward: **{row['reward_gold']:,} gold**, **{row['reward_xp']:,} XP**"),
                inline=False)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="questabandon", description="Abandon one of your active quests.")
    async def questabandon(self, ctx, quest_id: int):
        result = await self.bot.pool.execute("""
            UPDATE botty_player_quests SET status='abandoned'
            WHERE id=$1 AND user_id=$2 AND status='active';
        """, quest_id, ctx.author.id)
        if result.endswith(" 1"):
            return await ctx.send(f"Quest #{quest_id} abandoned. No reward was granted.")
        await ctx.send("That active quest wasn't found.")

    async def record_adventure(self, user_id: int, difficulty: int):
        """Advance quests only after the RPG has verified a successful adventure."""
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch("""
                    SELECT id, target_count, progress, reward_gold, reward_xp
                    FROM botty_player_quests
                    WHERE user_id=$1 AND status='active' AND min_difficulty <= $2
                    ORDER BY id FOR UPDATE;
                """, user_id, difficulty)
                completed_quests = []
                for quest in rows:
                    progress = quest["progress"] + 1
                    if progress >= quest["target_count"]:
                        completed = await conn.fetchval("""
                            UPDATE botty_player_quests
                            SET progress=$2, status='completed', completed_at=NOW()
                            WHERE id=$1 AND status='active' RETURNING id;
                        """, quest["id"], progress)
                        if completed:
                            completed_quests.append((quest["id"], quest["reward_gold"], quest["reward_xp"]))
                            await conn.execute(
                                'UPDATE profile SET money=money+$1, xp=xp+$2 WHERE "user"=$3;',
                                quest["reward_gold"], quest["reward_xp"], user_id)
                    else:
                        await conn.execute(
                            "UPDATE botty_player_quests SET progress=$2 WHERE id=$1 AND status='active';",
                            quest["id"], progress
                        )
                return completed_quests


async def setup(bot):
    await bot.add_cog(Quests(bot))
