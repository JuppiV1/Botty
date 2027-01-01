"""
The BottyRPG Discord Bot
Copyright (C) 2018-2021 Diniboy and Gelbpunkt

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""
from bottyrpg.paths import ASSETS_DIR
import asyncio
import datetime
import re

from decimal import Decimal

import discord

from discord.enums import ButtonStyle
from discord.errors import NotFound
from discord.ext import commands
from discord.ui.button import Button

from bottyrpg.classes.classes import Raider
from bottyrpg.classes.classes import from_string as class_from_string
from bottyrpg.classes.converters import IntGreaterThan, UserWithCharacter
from bottyrpg.cogs.shard_communication import user_on_cooldown as user_cooldown
from bottyrpg.utils import random
from bottyrpg.utils.checks import AlreadyRaiding, has_char, is_gm, is_god
from bottyrpg.utils.godspawns_store import load_spawns
from bottyrpg.utils.i18n import _, locale_doc
from bottyrpg.utils.joins import JoinView


def raid_channel():
    def predicate(ctx):
        return (
            ctx.bot.config.bot.is_beta
            or ctx.channel.id == ctx.bot.config.game.raid_channel
        )

    return commands.check(predicate)


def raid_free():
    async def predicate(ctx):
        ttl = await ctx.bot.redis.execute_command("TTL", "special:raid")
        if ttl != -2:
            raise AlreadyRaiding("There is already a raid ongoing.")
        return True

    return commands.check(predicate)


def is_cm():
    def predicate(ctx) -> bool:
        return (
            ctx.guild.id == ctx.bot.config.game.support_server_id
            and 491353140042530826 in [r.id for r in ctx.author.roles]
        )

    return commands.check(predicate)


class Raid(commands.Cog):
    """Raids are only available in the support server. Use the support command for an invite link."""

    def __init__(self, bot):
        self.bot = bot

        self.boss = None
        self.allow_sending = discord.PermissionOverwrite(
            send_messages=True, read_messages=True
        )
        self.deny_sending = discord.PermissionOverwrite(
            send_messages=False, read_messages=False
        )
        self.read_only = discord.PermissionOverwrite(
            send_messages=False, read_messages=True
        )

    async def _lock_channel(self, ctx, overwrite) -> None:
        """Lock/unlock @everyone in the raid channel. The raid still runs if the bot lacks the
        Manage Channels / Manage Permissions permission (it just can't lock the channel)."""
        try:
            await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=overwrite)
        except (discord.Forbidden, discord.HTTPException) as e:
            await ctx.send(
                f"(Couldn't change channel permissions: {e}. Give me Manage Channels to lock chat during raids.)"
            )

    def getfinaldmg(self, damage: Decimal, defense):
        return v if (v := damage - defense) > 0 else 0

    async def set_raid_timer(self):
        await self.bot.redis.execute_command(
            "SET",
            "special:raid",
            "running",  # ctx isn't available
            "EX",
            3600,  # signup period + time until timeout
        )

    async def clear_raid_timer(self):
        await self.bot.redis.execute_command("DEL", "special:raid")

    @is_gm()
    @commands.command(hidden=True)
    async def alterraid(self, ctx, newhp: IntGreaterThan(0)):
        """[Bot Admin only] Change a raid boss' HP."""
        if not self.boss:
            return await ctx.send("No Boss active!")
        self.boss.update(hp=newhp, initial_hp=newhp)
        try:
            spawnmsg = await ctx.channel.fetch_message(self.boss["message"])
            edited_embed = spawnmsg.embeds[0]
            edited_embed.description = re.sub(
                r"\d+(,*\d)+ HP", f"{newhp:,.0f} HP", edited_embed.description
            )
            edited_embed.set_image(url="attachment://dragon.webp")
            await spawnmsg.edit(embed=edited_embed)
        except discord.NotFound:
            return await ctx.send("Could not edit Boss HP!")
        await ctx.send("Boss HP updated!")

    @is_gm()
    @raid_channel()
    @raid_free()
    @commands.command(hidden=True, brief=_("Start a Zerekiel raid"))
    async def spawn(self, ctx, hp: IntGreaterThan(0)):
        """[Bot Admin only] Starts a raid."""
        await self.set_raid_timer()

        self.boss = {"hp": hp, "initial_hp": hp, "min_dmg": 100, "max_dmg": 500}
        joined = []

        for member_id in self.bot.cogs["Patreon"].ruby_or_above:
            try:
                joined.append(await ctx.guild.fetch_member(member_id))
            except NotFound:
                pass

        await self._lock_channel(ctx, self.read_only)

        fi = discord.File(f"{ASSETS_DIR}/other/dragon.webp")
        em = discord.Embed(
            title="Zerekiel Spawned",
            description=(
                f"This boss has {self.boss['hp']:,.0f} HP and has high-end loot!\nThe"
                " evil dragon will be vulnerable in 15 Minutes!"
            ),
            color=self.bot.config.game.primary_colour,
        )
        em.set_image(url="attachment://dragon.webp")
        em.set_thumbnail(url=ctx.author.display_avatar.url)

        view = JoinView(
            Button(style=ButtonStyle.primary, label="Join the raid!"),
            message=_("You joined the raid."),
            timeout=60 * 15,
        )

        spawnmsg = await ctx.send(embed=em, file=fi, view=view)

        self.boss.update(message=spawnmsg.id)

        if not self.bot.config.bot.is_beta:
            if not self.bot.config.bot.is_custom:
                summary_channel = self.bot.get_channel(506_167_065_464_406_041)
                raid_ping = await summary_channel.send(
                    "@everyone Zerekiel spawned! 15 Minutes until he is vulnerable...",
                    allowed_mentions=discord.AllowedMentions.all(),
                )
                try:
                    await raid_ping.publish()
                except discord.Forbidden:
                    await summary_channel.send(
                        "Error! Couldn't publish message. Please publish manually"
                        f" {ctx.author.mention}"
                    )
                else:
                    await summary_channel.send(
                        "Message has been published!", delete_after=10
                    )

            await asyncio.sleep(300)
            await ctx.send("**The dragon will be vulnerable in 10 minutes**")
            await asyncio.sleep(300)
            await ctx.send("**The dragon will be vulnerable in 5 minutes**")
            await asyncio.sleep(180)
            await ctx.send("**The dragon will be vulnerable in 2 minutes**")
            await asyncio.sleep(60)
            await ctx.send("**The dragon will be vulnerable in 1 minute**")
            await asyncio.sleep(30)
            await ctx.send("**The dragon will be vulnerable in 30 seconds**")
            await asyncio.sleep(20)
            await ctx.send("**The dragon will be vulnerable in 10 seconds**")
            await asyncio.sleep(10)
        else:
            await asyncio.sleep(60)

        view.stop()

        await ctx.send(
            "**The dragon is vulnerable! Fetching participant data... Hang on!**"
        )

        raid = {}

        joined.extend(view.joined)

        async with self.bot.pool.acquire() as conn:
            for u in joined:
                if not (
                    profile := await conn.fetchrow(
                        'SELECT * FROM profile WHERE "user"=$1;', u.id
                    )
                ):
                    continue
                dmg, deff = await self.bot.get_raidstats(
                    u,
                    atkmultiply=profile["atkmultiply"],
                    defmultiply=profile["defmultiply"],
                    classes=profile["class"],
                    race=profile["race"],
                    guild=profile["guild"],
                    conn=conn,
                )
                raid[u] = {"hp": 250, "armor": deff, "damage": dmg}

        raiders_joined = len(raid)
        await ctx.send(f"**Done getting data! {raiders_joined} Raiders joined.**")
        start = datetime.datetime.utcnow()

        while (
            self.boss["hp"] > 0
            and len(raid) > 0
            and datetime.datetime.utcnow() < start + datetime.timedelta(minutes=45)
        ):
            target = random.choice(list(raid.keys()))  # the guy it will attack
            dmg = random.randint(
                self.boss["min_dmg"], self.boss["max_dmg"]
            )  # effective damage the dragon does
            finaldmg = self.getfinaldmg(dmg, raid[target]["armor"])
            raid[target]["hp"] -= finaldmg  # damage dealt
            if raid[target]["hp"] > 0:
                em = discord.Embed(
                    title="Zerekiel attacked!",
                    description=f"{target} now has {raid[target]['hp']} HP!",
                    colour=0xFFB900,
                )
            else:
                em = discord.Embed(
                    title="Zerekiel attacked!",
                    description=f"{target} died!",
                    colour=0xFFB900,
                )
            em.add_field(
                name="Theoretical Damage", value=finaldmg + raid[target]["armor"]
            )
            em.add_field(name="Shield", value=raid[target]["armor"])
            em.add_field(name="Effective Damage", value=finaldmg)
            em.set_author(name=str(target), icon_url=target.display_avatar.url)
            em.set_thumbnail(url=f"{self.bot.BASE_URL}/dragon.jpg")
            await ctx.send(target.mention, embed=em)
            if raid[target]["hp"] <= 0:
                del raid[target]
            dmg_to_take = sum(i["damage"] for i in raid.values())
            self.boss["hp"] -= dmg_to_take
            await asyncio.sleep(4)
            em = discord.Embed(title="The raid attacked the dragon!", colour=0xFF5C00)
            em.set_thumbnail(url=f"{self.bot.BASE_URL}/knight.jpg")
            em.add_field(name="Damage", value=dmg_to_take)
            if self.boss["hp"] > 0:
                em.add_field(name="HP left", value=self.boss["hp"])
            else:
                em.add_field(name="HP left", value="Dead!")
            await ctx.send(embed=em)
            await asyncio.sleep(4)

        if len(raid) == 0:
            m = await ctx.send("The raid was all wiped!")
            await m.add_reaction("\U0001F1EB")
            summary_text = (
                "Emoji_here The raid was all wiped! Zerekiel had"
                f" **{self.boss['hp']:,.3f}** health remaining. Better luck next time."
            )
        elif self.boss["hp"] < 1:
            raid_duration = datetime.datetime.utcnow() - start
            minutes = (raid_duration.seconds % 3600) // 60
            seconds = raid_duration.seconds % 60
            summary_duration = f"{minutes} minutes, {seconds} seconds"

            await self._lock_channel(ctx, self.allow_sending)

            highest_bid = [
                356_091_260_429_402_122,
                0,
            ]  # userid, amount

            def check(msg):
                try:
                    val = int(msg.content)
                except ValueError:
                    return False
                if msg.channel.id != ctx.channel.id or (msg.author not in raid):
                    return False
                if not val > highest_bid[1]:
                    return False
                if (
                    msg.author.id == highest_bid[0]
                ):  # don't allow a player to outbid themselves
                    return False
                return True

            page = commands.Paginator()
            for u in list(raid.keys()):
                page.add_line(u.mention)
            page.add_line(
                "The raid killed the boss!\nHe dropped a"
                f" {self.bot.cogs['Crates'].emotes.legendary} Legendary Crate!\nThe highest"
                " bid for it wins <:roosip:505447694408482846>\nSimply type how much"
                " you bid!"
            )
            for p in page.pages:
                await ctx.send(p[4:-4])

            while True:
                try:
                    msg = await self.bot.wait_for("message", timeout=60, check=check)
                except asyncio.TimeoutError:
                    break
                bid = int(msg.content)
                money = await self.bot.pool.fetchval(
                    'SELECT money FROM profile WHERE "user"=$1;', msg.author.id
                )
                if money and money >= bid:
                    highest_bid = [msg.author.id, bid]
                    await ctx.send(f"{msg.author.mention} bids **${msg.content}**!")
            msg = await ctx.send(
                f"Auction done! Winner is <@{highest_bid[0]}> with"
                f" **${highest_bid[1]}**!\nGiving Legendary Crate..."
            )
            money = await self.bot.pool.fetchval(
                'SELECT money FROM profile WHERE "user"=$1;', highest_bid[0]
            )
            if money >= highest_bid[1]:
                async with self.bot.pool.acquire() as conn:
                    await conn.execute(
                        'UPDATE profile SET "money"="money"-$1,'
                        ' "crates_legendary"="crates_legendary"+1 WHERE "user"=$2;',
                        highest_bid[1],
                        highest_bid[0],
                    )
                    await self.bot.log_transaction(
                        ctx,
                        from_=highest_bid[0],
                        to=2,
                        subject="money",
                        data={"Amount": highest_bid[1]},
                        conn=conn,
                    )
                await msg.edit(content=f"{msg.content} Done!")
                summary_crate = (
                    f"Emoji_here Legendary crate {self.bot.cogs['Crates'].emotes.legendary} "
                    f"sold to: **<@{highest_bid[0]}>** for **${highest_bid[1]:,.0f}**"
                )
            else:
                await ctx.send(
                    f"<@{highest_bid[0]}> spent the money in the meantime... Meh!"
                    " Noone gets it then, pah!\nThis incident has been reported and"
                    " they will get banned if it happens again. Cheers!"
                )
                summary_crate = (
                    "Emoji_here The Legendary Crate was not given to anyone since the"
                    f" supposed winning bidder <@{highest_bid[0]}> spent the money in"
                    " the meantime. They will get banned if it happens again."
                )

            cash_pool = int(self.boss["initial_hp"] / 4)
            survivors = len(raid)
            cash = int(cash_pool / survivors)  # what da hood gets per survivor
            users = [u.id for u in raid]
            await self.bot.pool.execute(
                'UPDATE profile SET "money"="money"+$1 WHERE "user"=ANY($2);',
                cash,
                users,
            )
            await ctx.send(
                f"**Gave ${cash:,.0f} of Zerekiel's ${cash_pool:,.0f} drop to all"
                " survivors!**"
            )

            summary_text = (
                f"Emoji_here Defeated in: **{summary_duration}**\n"
                f"{summary_crate}\n"
                f"Emoji_here Payout per survivor: **${cash:,.0f}**\n"
                f"Emoji_here Survivors: **{survivors}**"
            )

        else:
            m = await ctx.send(
                "The raid did not manage to kill Zerekiel within 45 Minutes... He"
                " disappeared!"
            )
            await m.add_reaction("\U0001F1EB")
            summary_text = (
                "Emoji_here The raid did not manage to kill Zerekiel within 45"
                f" Minutes... He disappeared with **{self.boss['hp']:,.3f}** health"
                " remaining."
            )

        await asyncio.sleep(30)
        await self._lock_channel(ctx, self.deny_sending)
        await self.clear_raid_timer()

        if not self.bot.config.bot.is_beta:
            summary = (
                "**Raid result:**\n"
                f"Emoji_here Health: **{self.boss['initial_hp']:,.0f}**\n"
                f"{summary_text}\n"
                f"Emoji_here Raiders joined: **{raiders_joined}**"
            )
            summary = summary.replace(
                "Emoji_here",
                ":small_blue_diamond:" if self.boss["hp"] < 1 else ":vibration_mode:",
            )
            summary_msg = await summary_channel.send(summary)
            try:
                await summary_msg.publish()
            except discord.Forbidden:
                await summary_channel.send(
                    "Error! Couldn't publish message. Please publish manually"
                    f" {ctx.author.mention}"
                )
            else:
                await summary_channel.send(
                    "Message has been published!", delete_after=10
                )

        self.boss = None

    @raid_free()
    @commands.command(brief=_("Start a custom god raid"))
    async def godspawn(self, ctx, name: str, hp: IntGreaterThan(0)):
        """[God only] Starts a custom raid made with `gm godspawn add`."""
        spawn = next((s for s in load_spawns() if s["name"] == name.lower()), None)
        if spawn is None:
            return await ctx.send("There is no custom god spawn with that name.")
        player_god = self.bot.gods.get(ctx.author.id)
        if ctx.author.id not in self.bot.config.game.game_masters and (
            player_god is None or player_god["name"] != spawn["god"]
        ):
            return await ctx.send(f"Only {spawn['god']} can start this raid.")
        god, boss_name = spawn["god"], spawn["boss"]

        await self.set_raid_timer()
        self.boss = {"hp": hp, "min_dmg": spawn["min_dmg"], "max_dmg": spawn["max_dmg"]}
        try:
            await self._lock_channel(ctx, self.read_only)
            view = JoinView(
                Button(style=ButtonStyle.primary, label="Join the raid!"),
                message=_("You joined the raid."),
                timeout=60 * 15,
            )
            await ctx.send(
                f"**{boss_name}** has appeared! It has {hp} HP and will be vulnerable in"
                f" 15 Minutes.\n\n**Only followers of {god} may join.**",
                view=view,
            )
            if not self.bot.config.bot.is_beta:
                for wait, left in ((300, "10 minutes"), (300, "5 minutes"), (180, "2 minutes"),
                                   (60, "1 minute"), (30, "30 seconds"), (20, "10 seconds")):
                    await asyncio.sleep(wait)
                    await ctx.send(f"**{boss_name} will be vulnerable in {left}**")
                await asyncio.sleep(10)
            else:
                await asyncio.sleep(60)
            view.stop()
            await ctx.send(f"**{boss_name} is vulnerable! Fetching participant data... Hang on!**")

            async with self.bot.pool.acquire() as conn:
                raid = {}
                for u in view.joined:
                    profile = await conn.fetchrow('SELECT * FROM profile WHERE "user"=$1;', u.id)
                    if not profile or profile["god"] != god:
                        continue
                    try:
                        dmg, deff = await self.bot.get_raidstats(
                            u,
                            atkmultiply=profile["atkmultiply"],
                            defmultiply=profile["defmultiply"],
                            classes=profile["class"],
                            race=profile["race"],
                            guild=profile["guild"],
                            god=profile["god"],
                            conn=conn,
                        )
                    except ValueError:
                        continue
                    raid[u] = {"hp": 250, "armor": deff, "damage": dmg}
            await ctx.send("**Done getting data!**")

            start = datetime.datetime.utcnow()
            while (
                self.boss["hp"] > 0
                and raid
                and datetime.datetime.utcnow() < start + datetime.timedelta(minutes=45)
            ):
                target = random.choice(list(raid.keys()))
                dmg = self.getfinaldmg(
                    random.randint(self.boss["min_dmg"], self.boss["max_dmg"]), raid[target]["armor"]
                )
                raid[target]["hp"] -= dmg
                em = discord.Embed(
                    title=f"{boss_name} attacks the followers of {god}!",
                    description=f"{target} now has {raid[target]['hp']} HP!"
                    if raid[target]["hp"] > 0
                    else f"{target} died!",
                    colour=0xFFB900,
                )
                em.add_field(name="Theoretical Damage", value=dmg + raid[target]["armor"])
                em.add_field(name="Shield", value=raid[target]["armor"])
                em.add_field(name="Effective Damage", value=dmg)
                em.set_author(name=str(target), icon_url=target.display_avatar.url)
                await ctx.send(embed=em)
                if raid[target]["hp"] <= 0:
                    del raid[target]
                dmg_to_take = sum(i["damage"] for i in raid.values())
                self.boss["hp"] -= dmg_to_take
                await asyncio.sleep(4)
                em = discord.Embed(title=f"The followers attacked {boss_name}!", colour=0xFF5C00)
                em.add_field(name="Damage", value=dmg_to_take)
                em.add_field(name="HP left", value=self.boss["hp"] if self.boss["hp"] > 0 else "Dead!")
                await ctx.send(embed=em)
                await asyncio.sleep(4)

            if not raid:
                await ctx.send("The raid was all wiped!")
            elif self.boss["hp"] < 1:
                await self._lock_channel(ctx, self.allow_sending)
                winner = random.choice(list(raid.keys()))
                await self.bot.pool.execute(
                    'UPDATE profile SET "crates_legendary"="crates_legendary"+1 WHERE "user"=$1;',
                    winner.id,
                )
                await ctx.send(
                    f"{boss_name} was defeated! {god} has gracefully given {winner.mention} a"
                    " legendary crate for their efforts."
                )
                cash = int(hp / 4 / len(raid))
                await self.bot.pool.execute(
                    'UPDATE profile SET money=money+$1 WHERE "user"=ANY($2);',
                    cash,
                    [u.id for u in raid],
                )
                await ctx.send(f"**Gave ${cash} of {boss_name}'s ${int(hp / 4)} drop to all survivors!**")
            else:
                await ctx.send(f"The raid did not manage to defeat {boss_name} within 45 Minutes...")
            await asyncio.sleep(30)
        finally:
            await self._lock_channel(ctx, self.deny_sending)
            await self.clear_raid_timer()
            self.boss = None

    def getpriceto(self, level: float):
        return sum(i * 25000 for i in range(1, int(level * 10) - 9))

    @commands.group(invoke_without_command=True, brief=_("Increase your raidstats"))
    @locale_doc
    async def increase(self, ctx):
        _(
            """Upgrade your raid damage or defense multiplier. These will affect your performance in raids and raidbattles."""
        )
        await ctx.send(
            _(
                "Use `{prefix}increase damage/defense` to upgrade your raid"
                " damage/defense multiplier by 10%."
            ).format(prefix=ctx.clean_prefix)
        )

    @user_cooldown(60, identifier="increase")
    @has_char()
    @increase.command(brief=_("Upgrade your raid damage"))
    @locale_doc
    async def damage(self, ctx):
        _("""Increase your raid damage.""")
        newlvl = ctx.character_data["atkmultiply"] + Decimal("0.1")
        price = self.getpriceto(newlvl)
        if ctx.character_data["money"] < price:
            return await ctx.send(
                _(
                    "Upgrading your weapon attack raid multiplier to {newlvl} costs"
                    " **${price}**, you are too poor."
                ).format(newlvl=newlvl, price=price)
            )
        if not await ctx.confirm(
            _(
                "Upgrading your weapon attack raid multiplier to {newlvl} costs"
                " **${price}**, proceed?"
            ).format(newlvl=newlvl, price=price)
        ):
            return
        async with self.bot.pool.acquire() as conn:
            if not await self.bot.has_money(ctx.author, price, conn=conn):
                return await ctx.send(
                    _(
                        "Upgrading your weapon attack raid multiplier to {newlvl} costs"
                        " **${price}**, you are too poor."
                    ).format(newlvl=newlvl, price=price)
                )
            await conn.execute(
                'UPDATE profile SET "atkmultiply"=$1, "money"="money"-$2 WHERE'
                ' "user"=$3;',
                newlvl,
                price,
                ctx.author.id,
            )
            await self.bot.log_transaction(
                ctx,
                from_=ctx.author.id,
                to=2,
                subject="money",
                data={"Amount": price},
                conn=conn,
            )
        await ctx.send(
            _(
                "You upgraded your weapon attack raid multiplier to {newlvl} for"
                " **${price}**."
            ).format(newlvl=newlvl, price=price)
        )

    @user_cooldown(60, identifier="increase")
    @has_char()
    @increase.command(brief=_("Upgrade your raid defense"))
    @locale_doc
    async def defense(self, ctx):
        _("""Increase your raid defense.""")
        newlvl = ctx.character_data["defmultiply"] + Decimal("0.1")
        price = self.getpriceto(newlvl)
        if ctx.character_data["money"] < price:
            return await ctx.send(
                _(
                    "Upgrading your shield defense raid multiplier to {newlvl} costs"
                    " **${price}**, you are too poor."
                ).format(newlvl=newlvl, price=price)
            )
        if not await ctx.confirm(
            _(
                "Upgrading your shield defense raid multiplier to {newlvl} costs"
                " **${price}**, proceed?"
            ).format(newlvl=newlvl, price=price)
        ):
            return
        async with self.bot.pool.acquire() as conn:
            if not await self.bot.has_money(ctx.author, price, conn=conn):
                return await ctx.send(
                    _(
                        "Upgrading your shield defense raid multiplier to {newlvl}"
                        " costs **${price}**, you are too poor."
                    ).format(newlvl=newlvl, price=price)
                )
            await conn.execute(
                'UPDATE profile SET "defmultiply"=$1, "money"="money"-$2 WHERE'
                ' "user"=$3;',
                newlvl,
                price,
                ctx.author.id,
            )
            await self.bot.log_transaction(
                ctx,
                from_=ctx.author.id,
                to=2,
                subject="money",
                data={"Amount": price},
                conn=conn,
            )
        await ctx.send(
            _(
                "You upgraded your shield defense raid multiplier to {newlvl} for"
                " **${price}**."
            ).format(newlvl=newlvl, price=price)
        )

    @has_char()
    @commands.command(brief=_("View your (or someone else's) raid stats"))
    @locale_doc
    async def raidstats(self, ctx, user: UserWithCharacter = None):
        _(
            """`[user]` - Whose raidstats to view; defaults to you

            View your raidstats, or those of another player with a character. These will affect your performance in raids and raidbattles."""
        )
        if user is None:
            data, who = ctx.character_data, ctx.author.mention
        else:
            data, who = ctx.user_data, f"**{user.display_name}**"  # filled in by UserWithCharacter
        atk = data["atkmultiply"]
        deff = data["defmultiply"]
        atkp = self.getpriceto(atk + Decimal("0.1"))
        deffp = self.getpriceto(deff + Decimal("0.1"))
        classes = [class_from_string(c) for c in data["class"]]
        for c in classes:
            if c and c.in_class_line(Raider):
                tier = c.class_grade()
                atk += Decimal("0.1") * tier
                deff += Decimal("0.1") * tier
        if buildings := await self.bot.get_city_buildings(data["guild"]):
            atk += Decimal("0.1") * buildings["raid_building"]
            deff += Decimal("0.1") * buildings["raid_building"]
        raid_buff = await self.bot.get_city_temporary_buff(data["guild"], "raid")
        if raid_buff:
            raid_factor = Decimal(str(1 + raid_buff / 100))
            atk *= raid_factor
            deff *= raid_factor
        await ctx.send(
            _(
                "**{author}'s raid multipliers**\nDamage Multiplier: x{atk} (Upgrading:"
                " ${atkp})\nDefense Multiplier: x{deff} (Upgrading: ${deffp})"
            ).format(author=who, atk=atk, atkp=atkp, deff=deff, deffp=deffp)
        )

    @commands.command(brief=_("Did somebody say Raid?"))
    @locale_doc
    async def raid(self, ctx):
        _("""Informs you about joining raids.""")
        await ctx.send(
            _(
                "Did you ever want to join together with other players to defeat the"
                " dragon that roams this land? Raids got you covered!\nJoin the support"
                " server (`{prefix}support`) for more information."
            ).format(prefix=ctx.clean_prefix)
        )


async def setup(bot):
    await bot.add_cog(Raid(bot))
