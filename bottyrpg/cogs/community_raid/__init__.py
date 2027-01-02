"""Persistent stamina-based cooperative Trials, separate from BottyRPG raids."""
import logging
import random
import secrets
from datetime import datetime, timedelta, timezone

import discord
from discord.ext import commands, tasks

SHOP = {
    "time": {"price": 25, "column": "time_booster", "label": "Time Booster"},
    "luck": {"price": 20, "column": "luck_booster", "label": "Luck Booster"},
    "money": {"price": 25, "column": "money_booster", "label": "Money Booster"},
}
logger = logging.getLogger(__name__)

MAX_STAMINA = 5
STAMINA_REGEN_SECONDS = 600
STAMINA_COST = 1
SPAWN_COOLDOWN_SECONDS = 7200
DEFAULT_MAX_PLAYERS = 10
MAX_CUSTOM_PLAYERS = 100
BOSS_LEVEL_MIN = 1
BOSS_LEVEL_MAX = 30
BOSS_HP_PER_LEVEL_MIN = 800
BOSS_HP_PER_LEVEL_MAX = 900
BOSS_NAMES = ("Ashen Wyrm", "Void Colossus", "Elder Hydra", "Dread Titan", "Abyssal Drake", "Frostbound Behemoth")


def calculate_player_damage(
    attack: float, defense: float, level: int, raid_multiplier: float = 1.0, rng=random
) -> int:
    """Calculate Trial damage using half the bonus portion of the raid-stat multiplier."""
    base = 50 + max(0, attack) * 25 + max(0, defense) * 3 + max(0, level) * 2
    trial_multiplier = max(0.0, raid_multiplier) / 2
    return max(1, int(base * trial_multiplier * rng.uniform(0.9, 1.1)))


def calculate_boss_hp(level: int, rng=random) -> int:
    """Scale boss HP to the two-hour stamina budget: 800–900 HP per boss level."""
    per_level = rng.randint(BOSS_HP_PER_LEVEL_MIN, BOSS_HP_PER_LEVEL_MAX)
    return max(1, level) * per_level


def resolve_trial_round(hp: int, damage_by_player: dict[int, int]) -> int:
    return max(0, hp - sum(damage_by_player.values()))


def calculate_trial_medals(damage: int) -> int:
    """Return zero for idle joiners; active contributors receive at least five medals."""
    if damage <= 0:
        return 0
    return min(100, 5 + damage // 500)


def build_final_contributions(total_damage: dict[int, int], won: bool) -> str:
    lines = []
    contributors = ((user_id, damage) for user_id, damage in total_damage.items() if damage > 0)
    for user_id, damage in sorted(contributors, key=lambda pair: pair[1], reverse=True)[:15]:
        line = f"<@{user_id}> — **{damage:,}** damage"
        if won:
            line += f" · **{calculate_trial_medals(damage)}** medals"
        lines.append(line)
    return ("\n".join(lines) or "No contributions recorded.")[:1024]


def stamina_after_regen(stamina: int, updated_at: datetime, now: datetime | None = None) -> tuple[int, datetime]:
    """Return regenerated stamina and the timestamp for the unspent regen remainder."""
    now = now or datetime.now(timezone.utc)
    elapsed = max(0, int((now - updated_at).total_seconds()))
    gained = min(MAX_STAMINA - stamina, elapsed // STAMINA_REGEN_SECONDS)
    if stamina + gained >= MAX_STAMINA:
        return MAX_STAMINA, now
    return stamina + gained, updated_at + timedelta(seconds=gained * STAMINA_REGEN_SECONDS)


def make_trial_embed(
    trial: dict, participants: int, roster: list[str] | None = None,
    stamina_note: str | None = None,
) -> discord.Embed:
    visibility = "Public" if trial["is_public"] else "Private"
    started = trial["started_at"] is not None
    expires = trial["expires_at"]
    expiry_text = f"<t:{int(expires.timestamp())}:R>" if expires else "in 2 hours"
    roster_text = ", ".join(roster or []) or "No players have joined yet."
    embed = discord.Embed(
        title=(f"🌀 Trial #{trial['code']} — {trial['boss_name']}" if trial["is_public"] else f"🌀 Private Trial — {trial['boss_name']}"),
        description=(
            f"**Boss level:** {trial['boss_level']}\n"
            f"**Boss HP:** {trial['current_hp']:,} / {trial['max_hp']:,}\n"
            f"**Players:** {participants}/{trial['max_players']}\n"
            f"**Trial Lead:** <@{trial['creator_id']}>\n"
            f"**Visibility:** {visibility}\n"
            f"**State:** {'Battle started' if started else 'Waiting for players'}\n"
            f"**Expires:** {expiry_text}\n\n"
            f"**Lobby roster:** {roster_text}\n\n"
            + ("Attack with `b trial attack`. " if started else "The Trial Lead can start with `b trial start <id>`. ")
            + "Each attack costs 1 stamina. Stamina regenerates by 1 every 10 minutes up to 5."
        ),
        colour=discord.Colour.dark_purple(),
    )
    if stamina_note:
        embed.set_footer(text=stamina_note)
    return embed


class TrialView(discord.ui.View):
    """Persistent join and attack controls for one Trial."""

    def __init__(self, cog, code: str, is_public: bool = True, started: bool = False):
        super().__init__(timeout=None)
        self.cog = cog
        self.code = code
        self.join.custom_id = f"botty_trial_join:{code}"
        self.attack.custom_id = f"botty_trial_attack:{code}"
        if not is_public or started:
            self.remove_item(self.join)

    @discord.ui.button(label="Join Trial", style=discord.ButtonStyle.success, emoji="⚔️")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog._interaction_join(interaction, self.code)

    @discord.ui.button(label="Attack", style=discord.ButtonStyle.danger, emoji="🗡️")
    async def attack(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog._interaction_attack(interaction, self.code)


class CommunityRaids(commands.Cog):
    """Persistent Trial lobbies with per-player stamina and shared boss HP."""

    def __init__(self, bot):
        self.bot = bot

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
                    won BOOLEAN NOT NULL DEFAULT FALSE,
                    status TEXT NOT NULL DEFAULT 'unknown',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS botty_raid_participants (
                    raid_id BIGINT NOT NULL REFERENCES botty_raid_history(id) ON DELETE CASCADE,
                    user_id BIGINT NOT NULL,
                    damage BIGINT NOT NULL DEFAULT 0,
                    PRIMARY KEY (raid_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS botty_trials (
                    code VARCHAR(12) PRIMARY KEY,
                    guild_id BIGINT NOT NULL,
                    channel_id BIGINT NOT NULL,
                    message_id BIGINT,
                    creator_id BIGINT NOT NULL,
                    boss_name TEXT NOT NULL,
                    boss_level INTEGER NOT NULL,
                    max_hp BIGINT NOT NULL,
                    current_hp BIGINT NOT NULL,
                    max_players INTEGER NOT NULL DEFAULT 10,
                    is_public BOOLEAN NOT NULL DEFAULT FALSE,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    started_at TIMESTAMPTZ,
                    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '2 hours'),
                    auto_public_done BOOLEAN NOT NULL DEFAULT FALSE,
                    ended_at TIMESTAMPTZ
                );
                ALTER TABLE botty_trials ADD COLUMN IF NOT EXISTS started_at TIMESTAMPTZ;
                ALTER TABLE botty_trials ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ;
                ALTER TABLE botty_trials ADD COLUMN IF NOT EXISTS auto_public_done BOOLEAN NOT NULL DEFAULT FALSE;
                UPDATE botty_trials SET expires_at=created_at + INTERVAL '2 hours' WHERE expires_at IS NULL;
                ALTER TABLE botty_trials ALTER COLUMN expires_at SET DEFAULT (NOW() + INTERVAL '2 hours');
                ALTER TABLE botty_trials ALTER COLUMN expires_at SET NOT NULL;
                CREATE TABLE IF NOT EXISTS botty_trial_participants (
                    trial_code VARCHAR(12) NOT NULL REFERENCES botty_trials(code) ON DELETE CASCADE,
                    user_id BIGINT NOT NULL,
                    damage BIGINT NOT NULL DEFAULT 0,
                    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (trial_code, user_id)
                );
                CREATE TABLE IF NOT EXISTS botty_trial_stamina (
                    user_id BIGINT PRIMARY KEY,
                    stamina INTEGER NOT NULL DEFAULT 5 CHECK (stamina BETWEEN 0 AND 5),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS botty_trial_kicked_participants (
                    trial_code VARCHAR(12) NOT NULL REFERENCES botty_trials(code) ON DELETE CASCADE,
                    user_id BIGINT NOT NULL,
                    kicked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (trial_code, user_id)
                );
                CREATE TABLE IF NOT EXISTS botty_trial_spawn_cooldowns (
                    user_id BIGINT PRIMARY KEY,
                    next_spawn_at TIMESTAMPTZ NOT NULL
                );
                CREATE INDEX IF NOT EXISTS botty_trials_active_idx
                    ON botty_trials (status, is_public, created_at DESC);
            """)
            # The previous timed Trial implementation is retired, but its medals/shop remain.
            await conn.execute("""
                UPDATE botty_raid_history SET status='interrupted'
                WHERE status IN ('signup', 'battle');
            """)
            active = await conn.fetch(
                "SELECT code, message_id, is_public, started_at FROM botty_trials WHERE status='active' AND message_id IS NOT NULL;"
            )
        for row in active:
            self.bot.add_view(TrialView(self, row["code"], row["is_public"], row["started_at"] is not None), message_id=row["message_id"])
        if not self.trial_maintenance.is_running():
            self.trial_maintenance.start()

    def cog_unload(self):
        self.trial_maintenance.cancel()

    @tasks.loop(seconds=60)
    async def trial_maintenance(self):
        """Run maintenance defensively; one transient DB/API failure must not kill the loop."""
        try:
            await self._run_trial_maintenance()
        except Exception:
            logger.exception("Trial maintenance iteration failed; the next scheduled run will retry.")

    async def _run_trial_maintenance(self):
        """Expire two-hour Trials and publish empty waiting lobbies with under 45 minutes left."""
        expired = await self.bot.pool.fetch(
            "SELECT code, channel_id, message_id, boss_name FROM botty_trials "
            "WHERE status='active' AND expires_at <= NOW();"
        )
        await self.bot.pool.execute(
            "UPDATE botty_trials SET status='expired', ended_at=NOW() "
            "WHERE status='active' AND expires_at <= NOW();"
        )
        for trial in expired:
            if not trial["message_id"]:
                continue
            channel = self.bot.get_channel(trial["channel_id"])
            if channel is None:
                try:
                    channel = await self.bot.fetch_channel(trial["channel_id"])
                except discord.HTTPException:
                    continue
            try:
                message = await channel.fetch_message(trial["message_id"])
                embed = discord.Embed(
                    title=f"⌛ Trial Expired — {trial['boss_name']}",
                    description=f"Trial `{trial['code']}` expired after two hours.",
                    colour=discord.Colour.dark_grey(),
                )
                await message.edit(embed=embed, view=None)
            except discord.HTTPException:
                continue
        rows = await self.bot.pool.fetch(
            "UPDATE botty_trials t SET is_public=TRUE, auto_public_done=TRUE "
            "WHERE t.status='active' AND t.started_at IS NULL AND t.is_public=FALSE "
            "AND t.auto_public_done=FALSE AND t.expires_at <= NOW() + INTERVAL '45 minutes' "
            "AND NOT EXISTS (SELECT 1 FROM botty_trial_participants p WHERE p.trial_code=t.code) "
            "RETURNING t.code;"
        )
        for row in rows:
            await self._refresh_message(row["code"])

    @trial_maintenance.before_loop
    async def before_trial_maintenance(self):
        await self.bot.wait_until_ready()

    async def _trial(self, code: str):
        return await self.bot.pool.fetchrow(
            "SELECT * FROM botty_trials WHERE code=$1 AND status='active' AND expires_at > NOW();", code.upper()
        )

    async def _participant_count(self, code: str) -> int:
        return await self.bot.pool.fetchval(
            "SELECT count(*) FROM botty_trial_participants WHERE trial_code=$1;", code
        ) or 0

    async def _latest_joined_trial(self, user_id: int):
        """Return the most recently joined active Trial for no-ID member actions."""
        return await self.bot.pool.fetchrow(
            "SELECT t.* FROM botty_trials t "
            "JOIN botty_trial_participants p ON p.trial_code=t.code "
            "WHERE p.user_id=$1 AND t.status='active' AND t.expires_at > NOW() "
            "ORDER BY p.joined_at DESC LIMIT 1;",
            user_id,
        )

    async def _latest_owned_trial(self, user_id: int):
        """Return the user's newest active Trial for no-ID lead actions."""
        return await self.bot.pool.fetchrow(
            "SELECT * FROM botty_trials WHERE creator_id=$1 "
            "AND status='active' AND expires_at > NOW() "
            "ORDER BY created_at DESC LIMIT 1;",
            user_id,
        )

    async def _participant_roster(self, code: str) -> list[str]:
        rows = await self.bot.pool.fetch(
            "SELECT user_id FROM botty_trial_participants WHERE trial_code=$1 ORDER BY joined_at;",
            code,
        )
        return [f"<@{row['user_id']}>" for row in rows]

    async def _refresh_message(self, code: str):
        trial = await self._trial(code)
        if not trial or not trial["message_id"]:
            return
        channel = self.bot.get_channel(trial["channel_id"])
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(trial["channel_id"])
            except discord.HTTPException:
                return
        try:
            message = await channel.fetch_message(trial["message_id"])
            count = await self._participant_count(code)
            roster = await self._participant_roster(code)
            await message.edit(
                embed=make_trial_embed(trial, count, roster),
                view=TrialView(self, code, trial["is_public"], trial["started_at"] is not None),
            )
        except discord.HTTPException:
            return

    async def _join(self, user, code: str):
        code = code.upper()
        trial = await self._trial(code)
        if not trial:
            return False, "That Trial does not exist or has ended."
        if trial["guild_id"] and getattr(user, "guild", None) and user.guild.id != trial["guild_id"]:
            return False, "That Trial belongs to another server."
        profile = await self.bot.pool.fetchval('SELECT 1 FROM profile WHERE "user"=$1;', user.id)
        if not profile:
            return False, "You need a BottyRPG character to join a Trial."
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                locked = await conn.fetchrow(
                    "SELECT * FROM botty_trials WHERE code=$1 AND status='active' AND expires_at > NOW() FOR UPDATE;", code
                )
                if not locked:
                    return False, "That Trial has ended."
                if locked["started_at"] is not None:
                    return False, "This Trial has already started; its lobby is locked."
                kicked = await conn.fetchval(
                    "SELECT 1 FROM botty_trial_kicked_participants WHERE trial_code=$1 AND user_id=$2;",
                    code, user.id,
                )
                if kicked:
                    return False, "The Trial Lead kicked you from this Trial; you cannot rejoin it."
                existing = await conn.fetchval(
                    "SELECT 1 FROM botty_trial_participants WHERE trial_code=$1 AND user_id=$2;",
                    code, user.id,
                )
                if existing:
                    return True, "You're already in this Trial."
                count = await conn.fetchval(
                    "SELECT count(*) FROM botty_trial_participants WHERE trial_code=$1;", code
                )
                if count >= locked["max_players"]:
                    return False, "This Trial is full."
                await conn.execute(
                    "INSERT INTO botty_trial_participants (trial_code, user_id) VALUES ($1, $2);",
                    code, user.id,
                )
        return True, "You joined the Trial. Use b trial attack to attack the boss!"

    async def _interaction_join(self, interaction, code):
        # Acknowledge the component immediately; DB work and message refresh can exceed 3 seconds.
        await interaction.response.defer(ephemeral=True)
        ok, message = await self._join(interaction.user, code)
        await interaction.followup.send(message, ephemeral=True)
        if ok:
            await self._refresh_message(code)

    async def _load_combat_stats(self, user_id):
        async with self.bot.pool.acquire() as conn:
            profile = await conn.fetchrow(
                'SELECT xp, "class", race, atkmultiply, defmultiply FROM profile WHERE "user"=$1;',
                user_id,
            )
            if profile is None:
                return 1, 1.0, 0.0, 1.0
            items = await self.bot.get_equipped_items_for(user_id, conn=conn)
            attack, defense = await self.bot.get_damage_armor_for(
                user_id, items=items, classes=profile["class"], race=profile["race"], conn=conn
            )
        from bottyrpg.utils.misc import xptolevel
        level = int(xptolevel(profile["xp"] or 0))
        # atkmultiply/defmultiply are the RPG stat multipliers; use their mean as the raid
        # multiplier, then apply only half of its bonus in Trial damage.
        raid_multiplier = (float(profile["atkmultiply"] or 1) + float(profile["defmultiply"] or 1)) / 2
        return level, float(attack), float(defense), raid_multiplier

    async def _attack(self, user, code: str):
        code = code.upper()
        trial = await self._trial(code)
        if not trial:
            return False, "That Trial does not exist or has ended.", None
        participant = await self.bot.pool.fetchval(
            "SELECT 1 FROM botty_trial_participants WHERE trial_code=$1 AND user_id=$2;",
            code, user.id,
        )
        if not participant:
            return False, "Join this Trial before attacking.", None
        stats = await self._load_combat_stats(user.id)
        level, attack, defense, raid_multiplier = stats
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                locked = await conn.fetchrow(
                    "SELECT * FROM botty_trials WHERE code=$1 AND status='active' AND expires_at > NOW() FOR UPDATE;", code
                )
                if not locked:
                    return False, "The boss has already been defeated.", None
                if locked["started_at"] is None:
                    return False, "The Trial has not started yet. The Trial Lead must use btrialstart.", None
                # Materialize the row before locking it. SELECT FOR UPDATE cannot lock a
                # missing row, so two first-time attacks could otherwise both spend stamina.
                await conn.execute(
                    "INSERT INTO botty_trial_stamina (user_id, stamina) VALUES ($1, $2) "
                    "ON CONFLICT (user_id) DO NOTHING;",
                    user.id, MAX_STAMINA,
                )
                stamina = await conn.fetchrow(
                    "SELECT stamina, updated_at FROM botty_trial_stamina WHERE user_id=$1 FOR UPDATE;",
                    user.id,
                )
                now = datetime.now(timezone.utc)
                current, updated = stamina_after_regen(stamina["stamina"], stamina["updated_at"], now)
                if current < STAMINA_COST:
                    wait = STAMINA_REGEN_SECONDS - int((now - updated).total_seconds())
                    return False, f"You're out of stamina. Next stamina in about {max(1, (wait + 59)//60)} minute(s).", current
                damage = calculate_player_damage(attack, defense, level, raid_multiplier)
                current_hp = max(0, locked["current_hp"] - damage)
                await conn.execute(
                    "UPDATE botty_trial_stamina SET stamina=$1, updated_at=$2 WHERE user_id=$3;",
                    current - STAMINA_COST, updated, user.id,
                )
                await conn.execute(
                    "UPDATE botty_trial_participants SET damage=damage+$1 WHERE trial_code=$2 AND user_id=$3;",
                    damage, code, user.id,
                )
                await conn.execute(
                    "UPDATE botty_trials SET current_hp=$1 WHERE code=$2;", current_hp, code
                )
                if current_hp == 0:
                    await conn.execute(
                        "UPDATE botty_trials SET status='won', ended_at=NOW() WHERE code=$1;", code
                    )
                    rows = await conn.fetch(
                        "SELECT user_id, damage FROM botty_trial_participants WHERE trial_code=$1;",
                        code,
                    )
                    for row in rows:
                        # Joining alone is not a contribution and must never earn medals.
                        if row["damage"] <= 0:
                            continue
                        reward = calculate_trial_medals(row["damage"])
                        await conn.execute(
                            "INSERT INTO botty_raid_medals (user_id, medals) VALUES ($1, $2) "
                            "ON CONFLICT (user_id) DO UPDATE SET medals=botty_raid_medals.medals+EXCLUDED.medals;",
                            row["user_id"], reward,
                        )
        if current_hp == 0:
            return True, f"💥 You dealt **{damage:,}** damage and landed the final blow! The Trial is cleared; medals were awarded by contribution.", current - STAMINA_COST
        return True, f"⚔️ You dealt **{damage:,}** damage. Boss HP: **{current_hp:,}**. Stamina: **{current - STAMINA_COST}/{MAX_STAMINA}**.", current - STAMINA_COST

    async def _interaction_attack(self, interaction, code):
        # Acknowledge the component immediately; combat includes several DB round trips.
        await interaction.response.defer(ephemeral=True)
        ok, message, _ = await self._attack(interaction.user, code)
        await interaction.followup.send(message, ephemeral=True)
        await self._refresh_message(code)
        if ok and "final blow" in message:
            await self._post_victory(code)

    async def _post_victory(self, code):
        trial = await self.bot.pool.fetchrow("SELECT * FROM botty_trials WHERE code=$1;", code)
        if not trial or not trial["message_id"]:
            return
        rows = await self.bot.pool.fetch(
            "SELECT user_id, damage FROM botty_trial_participants "
            "WHERE trial_code=$1 AND damage > 0 ORDER BY damage DESC LIMIT 15;",
            code,
        )
        lines = [f"<@{r['user_id']}> — **{r['damage']:,}** damage" for r in rows]
        channel = self.bot.get_channel(trial["channel_id"])
        if channel:
            try:
                msg = await channel.fetch_message(trial["message_id"])
                embed = discord.Embed(
                    title=f"🏆 Trial Cleared: {trial['boss_name']}",
                    description="The boss has been defeated! Trial medals were awarded based on damage.",
                    colour=discord.Colour.gold(),
                )
                embed.add_field(name="Top contributors", value="\n".join(lines)[:1024] or "No contributions.", inline=False)
                await msg.edit(embed=embed, view=None)
            except discord.HTTPException:
                pass

    @commands.command(name="trial", help="Trial command group. Try: b trial spawn, b trial join <id>, b trial lobby, b trial attack.")
    async def trial_root(self, ctx):
        prefix = ctx.clean_prefix
        await ctx.send(
            "Trial commands\n"
            f"{prefix} trial spawn — spawn a private Trial\n"
            f"{prefix} trial join <id> — join a Trial\n"
            f"{prefix} trial lobby / {prefix} trial members — show your current Trial roster\n"
            f"{prefix} trial attack / {prefix} ta — attack your most recently joined Trial\n"
            f"{prefix} trial pub / {prefix} pub — make your newest Trial public\n"
            f"{prefix} trial priv / {prefix} priv — make your newest Trial private\n"
            f"{prefix} trials — list public Trials\n"
            f"{prefix} tm — check stamina"
        )

    @commands.command(name="trialspawn", aliases=["tsp"], help="Spawn a random-level Trial boss. Everyone has a 2-hour cooldown. Usage: b trial spawn [max_players] (owner may set 1–100; default 10).")
    async def trial_spawn(self, ctx, max_players: int | None = None):
        """Spawn a persistent Trial. Only the bot owner can override the default player cap."""
        is_owner = await self.bot.is_owner(ctx.author)
        if max_players is not None and not is_owner:
            return await ctx.send("Only the bot owner can change the Trial player limit.")
        capacity = DEFAULT_MAX_PLAYERS if max_players is None else max_players
        if not 1 <= capacity <= MAX_CUSTOM_PLAYERS:
            return await ctx.send(f"Player limit must be between 1 and {MAX_CUSTOM_PLAYERS}.")
        now = datetime.now(timezone.utc)
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                cooldown = await conn.fetchrow(
                    "INSERT INTO botty_trial_spawn_cooldowns (user_id, next_spawn_at) "
                    "VALUES ($1, $2) ON CONFLICT (user_id) DO UPDATE "
                    "SET next_spawn_at=EXCLUDED.next_spawn_at "
                    "WHERE botty_trial_spawn_cooldowns.next_spawn_at <= $3 "
                    "RETURNING next_spawn_at;",
                    ctx.author.id, now + timedelta(seconds=SPAWN_COOLDOWN_SECONDS), now,
                )
                if cooldown is None:
                    next_spawn = await conn.fetchval(
                        "SELECT next_spawn_at FROM botty_trial_spawn_cooldowns WHERE user_id=$1;",
                        ctx.author.id,
                    )
                    seconds = int((next_spawn - now).total_seconds())
                    return await ctx.send(f"You can spawn another Trial in about {max(1, (seconds+59)//60)} minute(s).")
                level = random.randint(BOSS_LEVEL_MIN, BOSS_LEVEL_MAX)
                boss = random.choice(BOSS_NAMES)
                hp = calculate_boss_hp(level)
                code = secrets.token_hex(4).upper()
                await conn.execute(
                    "INSERT INTO botty_trials (code, guild_id, channel_id, creator_id, boss_name, boss_level, max_hp, current_hp, max_players) "
                    "VALUES ($1, $2, $3, $4, $5, $6, $7, $7, $8);",
                    code, ctx.guild.id if ctx.guild else 0, ctx.channel.id, ctx.author.id,
                    boss, level, hp, capacity,
                )
                # The Trial Lead is automatically in their own lobby when they have a character.
                has_character = await conn.fetchval(
                    'SELECT 1 FROM profile WHERE "user"=$1;', ctx.author.id
                )
                if has_character:
                    await conn.execute(
                        "INSERT INTO botty_trial_participants (trial_code, user_id) VALUES ($1, $2) "
                        "ON CONFLICT (trial_code, user_id) DO NOTHING;",
                        code, ctx.author.id,
                    )
        trial = await self._trial(code)
        participants = await self._participant_count(code)
        roster = await self._participant_roster(code)
        view = TrialView(self, code, is_public=False)
        try:
            message = await ctx.send(embed=make_trial_embed(trial, participants, roster), view=view)
        except discord.HTTPException:
            await self.bot.pool.execute("UPDATE botty_trials SET status='interrupted', ended_at=NOW() WHERE code=$1;", code)
            raise
        await self.bot.pool.execute("UPDATE botty_trials SET message_id=$1 WHERE code=$2;", message.id, code)
        self.bot.add_view(TrialView(self, code, is_public=False), message_id=message.id)
        try:
            await ctx.author.send(
                f"Your Trial **{boss} (Level {level})** has spawned. Trial ID: `{code}`. "
                f"Share this ID so players can join with `b trial join {code}`."
            )
        except discord.Forbidden:
            await ctx.send("I couldn't DM you. Your Trial ID is shown here: " + f"`{code}`")
        await ctx.send(f"Trial **{boss}** spawned (Level **{level}**, **{hp:,} HP**). ID sent by DM.")

    @commands.command(name="trialjoin", aliases=["tj"], help="Join a Trial by its ID. Usage: b trial join <id>.")
    async def trial_join(self, ctx, code: str):
        ok, message = await self._join(ctx.author, code)
        await ctx.send(message)
        if ok:
            await self._refresh_message(code.upper())

    @commands.command(name="trials", aliases=["ts"], help="List active public Trials.")
    async def trials(self, ctx):
        rows = await self.bot.pool.fetch(
            "SELECT code, boss_name, boss_level, current_hp, max_hp, "
            "(SELECT count(*) FROM botty_trial_participants p WHERE p.trial_code=t.code) AS players, "
            "max_players FROM botty_trials t WHERE status='active' AND is_public=TRUE "
            "AND guild_id=$1 AND expires_at > NOW() ORDER BY created_at DESC LIMIT 20;",
            ctx.guild.id if ctx.guild else 0,
        )
        if not rows:
            return await ctx.send("There are no active public Trials right now.")
        lines = [
            f"`{r['code']}` — **{r['boss_name']}** Lv.{r['boss_level']} · "
            f"HP {r['current_hp']:,}/{r['max_hp']:,} · {r['players']}/{r['max_players']} players"
            for r in rows
        ]
        await ctx.send(embed=discord.Embed(title="🌐 Public Trials", description="\n".join(lines)))

    async def _set_visibility(self, ctx, code, public):
        trial = await self._trial(code)
        if not trial:
            return await ctx.send("That Trial does not exist or has ended.")
        if trial["creator_id"] != ctx.author.id and not await self.bot.is_owner(ctx.author):
            return await ctx.send("Only the Trial creator can change its visibility.")
        await self.bot.pool.execute(
            "UPDATE botty_trials SET is_public=$1 WHERE code=$2 AND status='active';",
            public, code.upper(),
        )
        await ctx.send(f"Trial `{code.upper()}` is now {'public' if public else 'private'}.")
        await self._refresh_message(code.upper())

    @commands.command(name="trialprivate", aliases=["tpriv", "priv", "trialpriv"], help="Make your newest active Trial private. Optional: supply a Trial ID.")
    async def trial_private(self, ctx, code: str | None = None):
        if code is None:
            trial = await self._latest_owned_trial(ctx.author.id)
            if trial is None:
                return await ctx.send("You don't have an active Trial to make private.")
            code = trial["code"]
        await self._set_visibility(ctx, code, False)

    @commands.command(name="trialpublic", aliases=["tpub", "pub", "trialpub"], help="Make your newest active Trial public. Optional: supply a Trial ID.")
    async def trial_public(self, ctx, code: str | None = None):
        if code is None:
            trial = await self._latest_owned_trial(ctx.author.id)
            if trial is None:
                return await ctx.send("You don't have an active Trial to make public.")
            code = trial["code"]
        await self._set_visibility(ctx, code, True)

    @commands.command(name="trialmembers", aliases=["tlobby", "tmem", "triallobby"], help="Show the roster of your most recently joined active Trial.")
    async def trial_members(self, ctx, code: str | None = None):
        if code is None:
            trial = await self._latest_joined_trial(ctx.author.id)
            if trial is None:
                return await ctx.send("You're not in an active Trial. Join one with b trial join <id>.")
            code = trial["code"]
        else:
            trial = await self._trial(code)
        if trial is None:
            return await ctx.send("That Trial does not exist or has ended.")
        if not trial["is_public"] and trial["creator_id"] != ctx.author.id:
            joined = await self.bot.pool.fetchval(
                "SELECT 1 FROM botty_trial_participants WHERE trial_code=$1 AND user_id=$2;",
                code.upper(), ctx.author.id,
            )
            if not joined:
                return await ctx.send("That is a private Trial. Join it with its ID before viewing the lobby.")
        count = await self._participant_count(code.upper())
        roster = await self._participant_roster(code.upper())
        embed = make_trial_embed(trial, count, roster)
        embed.title = f"👥 Trial Lobby — {trial['boss_name']}"
        await ctx.send(embed=embed)

    @commands.command(name="trialstart", aliases=["tstart"], help="Start your Trial and lock its lobby. Usage: b trial start <id>.")
    async def trial_start(self, ctx, code: str):
        code = code.upper()
        trial = await self._trial(code)
        if not trial:
            return await ctx.send("That Trial does not exist or has expired.")
        if trial["creator_id"] != ctx.author.id and not await self.bot.is_owner(ctx.author):
            return await ctx.send("Only the Trial Lead or bot owner can start this Trial.")
        if trial["started_at"] is not None:
            return await ctx.send("This Trial has already started.")
        if await self._participant_count(code) == 0:
            return await ctx.send("At least one player must join before the Trial can start.")
        started = await self.bot.pool.fetchval(
            "UPDATE botty_trials SET started_at=NOW() "
            "WHERE code=$1 AND status='active' AND expires_at > NOW() AND started_at IS NULL "
            "RETURNING code;",
            code,
        )
        if not started:
            return await ctx.send("This Trial has expired or has already started.")
        await self._refresh_message(code)
        await ctx.send(f"⚔️ Trial `{code}` has started! The lobby is now locked.")

    @commands.command(name="trialkick", aliases=["tk"], help="Remove and block a player from your waiting Trial. Usage: b trial kick <id> @member.")
    async def trial_kick(self, ctx, code: str, member: discord.Member):
        code = code.upper()
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                trial = await conn.fetchrow(
                    "SELECT * FROM botty_trials WHERE code=$1 AND status='active' AND expires_at > NOW() FOR UPDATE;",
                    code,
                )
                if not trial:
                    return await ctx.send("That Trial does not exist or has expired.")
                if trial["creator_id"] != ctx.author.id and not await self.bot.is_owner(ctx.author):
                    return await ctx.send("Only the Trial Lead or bot owner can kick players.")
                if trial["started_at"] is not None:
                    return await ctx.send("The Trial has started; its lobby is locked.")
                if member.id == trial["creator_id"]:
                    return await ctx.send("The Trial Lead cannot be kicked.")
                result = await conn.execute(
                    "DELETE FROM botty_trial_participants WHERE trial_code=$1 AND user_id=$2;",
                    code, member.id,
                )
                if result.endswith(" 0"):
                    return await ctx.send("That player is not in this Trial.")
                await conn.execute(
                    "INSERT INTO botty_trial_kicked_participants (trial_code, user_id) VALUES ($1, $2) "
                    "ON CONFLICT (trial_code, user_id) DO NOTHING;",
                    code, member.id,
                )
        await self._refresh_message(code)
        await ctx.send(f"Removed {member.mention} from Trial `{code}` and blocked them from rejoining.")

    @commands.command(name="trialattack", aliases=["ta"], help="Spend one stamina to attack. Uses your most recently joined active Trial; an ID is optional.")
    async def trial_attack(self, ctx, code: str | None = None):
        if code is None:
            trial = await self._latest_joined_trial(ctx.author.id)
            if trial is None:
                return await ctx.send("You're not in an active Trial. Join one with b trial join <id>.")
            code = trial["code"]
        code = code.upper()
        ok, message, _ = await self._attack(ctx.author, code)
        await ctx.send(message)
        await self._refresh_message(code)
        if ok and "final blow" in message:
            await self._post_victory(code)

    @commands.command(name="trialstatus", aliases=["tst"], help="Show a Trial's status. Usage: b trial status <id>.")
    async def trial_status(self, ctx, code: str):
        trial = await self._trial(code)
        if not trial:
            return await ctx.send("That Trial does not exist or has ended.")
        if not trial["is_public"] and trial["creator_id"] != ctx.author.id:
            joined = await self.bot.pool.fetchval(
                "SELECT 1 FROM botty_trial_participants WHERE trial_code=$1 AND user_id=$2;",
                code.upper(), ctx.author.id,
            )
            if not joined:
                return await ctx.send("That is a private Trial. You need its ID and must join to view it.")
        count = await self._participant_count(code.upper())
        roster = await self._participant_roster(code.upper())
        await ctx.send(embed=make_trial_embed(trial, count, roster))

    @commands.command(name="trialstamina", aliases=["tm"], help="Show your Trial stamina.")
    async def trial_stamina(self, ctx):
        # Use the same per-user row lock as attacks. A read-then-write outside a
        # transaction could overwrite an attack's stamina decrement with stale data.
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "INSERT INTO botty_trial_stamina (user_id, stamina) VALUES ($1, $2) "
                    "ON CONFLICT (user_id) DO NOTHING;",
                    ctx.author.id, MAX_STAMINA,
                )
                row = await conn.fetchrow(
                    "SELECT stamina, updated_at FROM botty_trial_stamina WHERE user_id=$1 FOR UPDATE;",
                    ctx.author.id,
                )
                now = datetime.now(timezone.utc)
                stamina, updated = stamina_after_regen(row["stamina"], row["updated_at"], now)
                await conn.execute(
                    "UPDATE botty_trial_stamina SET stamina=$1, updated_at=$2 WHERE user_id=$3;",
                    stamina, updated, ctx.author.id,
                )
        next_in = 0 if stamina == MAX_STAMINA else max(0, STAMINA_REGEN_SECONDS - int((now-updated).total_seconds()))
        await ctx.send(f"⚡ Trial stamina: **{stamina}/{MAX_STAMINA}**. "
                       + ("Fully charged." if stamina == MAX_STAMINA else f"Next stamina in **{max(1, (next_in+59)//60)} minute(s)**."))

    @commands.command(name="trialmedals", aliases=["tmed"], help="Show your current Trial medal balance.")
    async def trial_medals(self, ctx):
        medals = await self.bot.pool.fetchval(
            "SELECT medals FROM botty_raid_medals WHERE user_id=$1;", ctx.author.id
        ) or 0
        await ctx.send(f"🏅 {ctx.author.mention}, you have **{medals:,} Trial medals**.")

    @commands.command(name="trialshop", aliases=["tshop"], help="Browse boosters available in the Trial medal shop.")
    async def trial_shop(self, ctx):
        embed = discord.Embed(title="🏅 Trial Shop", colour=discord.Colour.gold())
        embed.description = "\n".join(
            f"**{item['label']}** — {item['price']} medals · {ctx.clean_prefix} trial buy {key}"
            for key, item in SHOP.items()
        )
        balance = await self.bot.pool.fetchval(
            "SELECT medals FROM botty_raid_medals WHERE user_id=$1;", ctx.author.id
        ) or 0
        embed.set_footer(text=f"Your balance: {balance} medals")
        await ctx.send(embed=embed)

    @commands.command(name="trialbuy", aliases=["tbuy"], help="Spend Trial medals on boosters. Usage: b trial buy <time|luck|money> [amount].")
    async def trial_buy(self, ctx, item: str, amount: int = 1):
        item = item.lower()
        if item not in SHOP or not 1 <= amount <= 100:
            return await ctx.send("Choose time, luck, or money, and an amount from 1 to 100.")
        offer = SHOP[item]
        cost = offer["price"] * amount
        profile_exists = await self.bot.pool.fetchval('SELECT 1 FROM profile WHERE "user"=$1;', ctx.author.id)
        if not profile_exists:
            return await ctx.send("You need a BottyRPG character to use the Trial shop.")
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "UPDATE botty_raid_medals SET medals=medals-$1 WHERE user_id=$2 AND medals >= $1 RETURNING medals;",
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
