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
import asyncio

from typing import Optional

import discord

from asyncpg.exceptions import UniqueViolationError
from discord.ext import commands
from discord.http import handle_message_parameters

from bottyrpg.classes.converters import CrateRarity, IntFromTo, IntGreaterThan, UserWithCharacter
from bottyrpg.classes.items import ItemType
from bottyrpg.cogs.shard_communication import user_on_cooldown as user_cooldown
from bottyrpg.utils import random
from bottyrpg.utils.checks import has_char, is_gm
from bottyrpg.utils.gods_store import save_gods
from bottyrpg.utils.godmonsters_store import load_god_monsters, save_god_monsters
from bottyrpg.utils.i18n import _, locale_doc


class GameMaster(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.top_auction = None
        self.auction_entry = None

    @is_gm()
    @commands.command(brief=_("Publish an announcement"))
    @locale_doc
    async def publish(self, ctx, message: discord.Message):
        _("Publish a message from an announement channel")

        try:
            await message.publish()
            await ctx.send(_("Message has been published!"))
        except discord.Forbidden:
            await ctx.send(_("This message is not from an announcement channel!"))

    @is_gm()
    @commands.command(
        aliases=["cleanshop", "cshop"], hidden=True, brief=_("Clean up the shop")
    )
    @locale_doc
    async def clearshop(self, ctx):
        _(
            """Remove items from the shop that have been there for more than 14 days, returning them to the owners' inventories.

            Only Game Masters can use this command."""
        )

        async with self.bot.pool.acquire() as conn:
            timed_out = await conn.fetch(
                """DELETE FROM market WHERE "published" + '14 days'::interval < NOW() RETURNING *;""",
                timeout=600,
            )
            await conn.executemany(
                'INSERT INTO inventory ("item", "equipped") VALUES ($1, $2);',
                [(i["item"], False) for i in timed_out],
                timeout=600,
            )
        await ctx.send(
            _("Cleared {num} shop items which timed out.").format(num=len(timed_out))
        )

    @is_gm()
    @commands.command(
        hidden=True, aliases=["gmcdc"], brief=_("Clear donator cache for a user")
    )
    @locale_doc
    async def gmcleardonatorcache(self, ctx, *, other: discord.Member):
        _(
            """`<other>` - A server member

            Clears the cached donator rank for a user globally, allowing them to use the new commands after donating.

            Only Game Masters can use this command."""
        )
        await self.bot.clear_donator_cache(other)
        await ctx.send(_("Done"))

    @is_gm()
    @commands.command(hidden=True, brief=_("Bot-ban a user"))
    @locale_doc
    async def gmban(self, ctx, other: int | discord.User, *, reason: str = ""):
        _(
            """`<other>` - A discord User

            Bans a user from the bot, prohibiting them from using commands and reactions.

            Only Game Masters can use this command."""
        )

        id_ = other if isinstance(other, int) else other.id

        try:
            await self.bot.pool.execute(
                'INSERT INTO bans ("user", "reason") VALUES ($1, $2);', id_, reason
            )
        except UniqueViolationError:
            await ctx.send(_("{other} is already banned.").format(other=other))

        self.bot.bans.add(id_)
        await self.bot.reload_bans()

        with handle_message_parameters(
            content="**{gm}** banned **{other}**.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                other=other,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(_("Banned: {other}").format(other=other))

    @is_gm()
    @commands.command(hidden=True, brief=_("Bot-unban a user"))
    @locale_doc
    async def gmunban(self, ctx, other: int | discord.User, *, reason: str = ""):
        _(
            """`<other>` - A discord User

            Unbans a user from the bot, allowing them to use commands and reactions again.

            Only Game Masters can use this command."""
        )

        id_ = other if isinstance(other, int) else other.id
        await self.bot.pool.execute('DELETE FROM bans WHERE "user"=$1;', id_)

        try:
            self.bot.bans.remove(id_)
            await self.bot.reload_bans()
        except KeyError:
            return await ctx.send(_("{other} is not banned.").format(other=other))

        with handle_message_parameters(
            content="**{gm}** unbanned **{other}**.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                other=other,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(_("Unbanned: {other}").format(other=other))

    @is_gm()
    @commands.command(hidden=True, brief=_("Create money"))
    @locale_doc
    async def gmgive(
        self,
        ctx,
        money: int,
        other: UserWithCharacter,
        *,
        reason: str = "",
    ):
        _(
            """`<money>` - the amount of money to generate for the user
            `<other>` - A discord User with a character
            `[reason]` - The reason this action was done, defaults to the command message link

            Gives a user money without subtracting it from the command author's balance.

            Only Game Masters can use this command."""
        )

        await self.bot.pool.execute(
            'UPDATE profile SET "money"="money"+$1 WHERE "user"=$2;', money, other.id
        )

        with handle_message_parameters(
            content="**{gm}** gave **${money}** to **{other}**.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                money=money,
                other=other,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(
            _(
                "Successfully gave **${money}** without a loss for you to **{other}**."
            ).format(money=money, other=other)
        )

    @is_gm()
    @commands.command(hidden=True, brief=_("Remove money"))
    @locale_doc
    async def gmremove(
        self,
        ctx,
        money: int,
        other: UserWithCharacter,
        *,
        reason: str = "",
    ):
        _(
            """`<money>` - the amount of money to remove from the user
            `<other>` - a discord User with character
            `[reason]` - The reason this action was done, defaults to the command message link

            Removes money from a user without adding it to the command author's balance.

            Only Game Masters can use this command."""
        )

        await self.bot.pool.execute(
            'UPDATE profile SET "money"="money"-$1 WHERE "user"=$2;', money, other.id
        )

        with handle_message_parameters(
            content="**{gm}** removed **${money}** from **{other}**.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                money=money,
                other=other,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(
            _("Successfully removed **${money}** from **{other}**.").format(
                money=money, other=other
            )
        )

    @is_gm()
    @commands.command(hidden=True, brief=_("Delete a character"))
    @locale_doc
    async def gmdelete(self, ctx, other: UserWithCharacter, *, reason: str = ""):
        _(
            """`<other>` - a discord User with character
            `[reason]` - The reason this action was done, defaults to the command message link

            Delete a user's profile. The user cannot be a Game Master.

            Only Game Masters can use this command."""
        )

        if other.id in ctx.bot.config.game.game_masters:  # preserve deletion of admins
            return await ctx.send(_("Very funny..."))

        async with self.bot.pool.acquire() as conn:
            g = await conn.fetchval(
                'DELETE FROM guild WHERE "leader"=$1 RETURNING id;', other.id
            )
            if g:
                await conn.execute(
                    'UPDATE profile SET "guildrank"=$1, "guild"=$2 WHERE "guild"=$3;',
                    "Member",
                    0,
                    g,
                )
                await conn.execute('DELETE FROM city_buffs WHERE "city" IN (SELECT "name" FROM city WHERE "owner"=$1);', g)
                await conn.execute('UPDATE city SET "owner"=1, thief_building=0, raid_building=0, trade_building=0, adventure_building=0 WHERE "owner"=$1;', g)
            partner = await conn.fetchval(
                'UPDATE profile SET "marriage"=$1 WHERE "marriage"=$2 RETURNING'
                ' "user";',
                0,
                other.id,
            )
            await conn.execute(
                'UPDATE children SET "mother"=$1, "father"=0 WHERE ("father"=$1 AND'
                ' "mother"=$2) OR ("father"=$2 AND "mother"=$1);',
                partner,
                other.id,
            )
            await self.bot.delete_profile(other.id, conn=conn)

        with handle_message_parameters(
            content="**{gm}** deleted **{other}**.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                other=other,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(_("Successfully deleted the character."))

    @is_gm()
    @commands.command(hidden=True, brief=_("Rename a character"))
    @locale_doc
    async def gmrename(self, ctx, target: UserWithCharacter, *, reason: str = ""):
        _(
            """`<target>` - a discord User with character
            `[reason]` - The reason this action was done, defaults to the command message link

            Rename a user's profile. The user cannot be a Game Master.

            Only Game Masters can use this command."""
        )

        if target.id in ctx.bot.config.game.game_masters:  # preserve renaming of admins
            return await ctx.send(_("Very funny..."))

        await ctx.send(
            _("What shall the character's name be? (min. 3 letters, max. 20)")
        )

        def mycheck(amsg):
            return (
                amsg.author == ctx.author
                and amsg.channel == ctx.channel
                and len(amsg.content) < 21
                and len(amsg.content) > 2
            )

        try:
            name = await self.bot.wait_for("message", timeout=60, check=mycheck)
        except asyncio.TimeoutError:
            return await ctx.send(_("Timeout expired."))

        await self.bot.pool.execute(
            'UPDATE profile SET "name"=$1 WHERE "user"=$2;', name.content, target.id
        )

        with handle_message_parameters(
            content="**{gm}** renamed **{target}** to **{name}**.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                target=target,
                name=name.content,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(_("Renamed."))

    @is_gm()
    @commands.command(hidden=True, brief=_("Create an item"))
    @locale_doc
    async def gmitem(
        self,
        ctx,
        stat: int,
        owner: UserWithCharacter,
        item_type: str.title,
        value: IntFromTo(0, 100000000),
        name: str,
        *,
        reason: str = "",
    ):
        _(
            """`<stat>` - the generated item's stat, must be between 0 and 100
            `<owner>` - a discord User with character
            `<item_type>` - the generated item's type, must be either Sword, Shield, Axe, Wand, Dagger, Knife, Spear, Bow, Hammer, Scythe or Howlet
            `<value>` - the generated item's value, a whole number from 0 to 100,000,000
            `<name>` - the generated item's name, should be in double quotes if the name has multiple words
            `[reason]` - The reason this action was done, defaults to the command message link

            Generate a custom item for a user.

            Only Game Masters can use this command."""
        )

        item_type = ItemType.from_string(item_type)

        if item_type is None:
            return await ctx.send(_("Invalid item type."))

        if not 0 <= stat <= 100:
            return await ctx.send(_("Invalid stat."))

        hand = item_type.get_hand().value
        await self.bot.create_item(
            name=name,
            value=value,
            type_=item_type.value,
            damage=stat if item_type != ItemType.Shield else 0,
            armor=stat if item_type == ItemType.Shield else 0,
            hand=hand,
            owner=owner,
        )

        message = "{gm} created a {item_type} with name {name} and stat {stat}.\n\nReason: *{reason}*".format(
            gm=ctx.author,
            item_type=item_type.value,
            name=name,
            stat=stat,
            reason=reason[:1000] or f"<{ctx.message.jump_url}>",
        )

        with handle_message_parameters(content=message) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel, params=params
            )

        for user in self.bot.owner_ids:
            user = await self.bot.get_user_global(user)
            await user.send(message)

        await ctx.send(_("Done."))

    @is_gm()
    @commands.command(hidden=True, brief=_("Create crates"))
    @locale_doc
    async def gmcrate(
        self,
        ctx,
        rarity: CrateRarity,
        amount: int,
        target: UserWithCharacter,
        *,
        reason: str = "",
    ):
        _(
            """`<rarity>` - the crates' rarity, can be common, uncommon, rare, magic or legendary
            `<amount>` - the amount of crates to generate for the given user, can be negative
            `<target>` - A discord User with character
            `[reason]` - The reason this action was done, defaults to the command message link

            Generate a set amount of crates of one rarity for a user.

            Only Game Masters can use this command."""
        )

        await self.bot.pool.execute(
            f'UPDATE profile SET "crates_{rarity}"="crates_{rarity}"+$1 WHERE'
            ' "user"=$2;',
            amount,
            target.id,
        )

        with handle_message_parameters(
            content="**{gm}** gave **{amount}** {rarity} crates to **{target}**.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                amount=amount,
                rarity=rarity,
                target=target,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(
            _("Successfully gave **{amount}** {rarity} crates to **{target}**.").format(
                amount=amount, target=target, rarity=rarity
            )
        )

    @is_gm()
    @commands.command(hidden=True, brief=_("Generate XP"))
    @locale_doc
    async def gmxp(
        self,
        ctx,
        target: UserWithCharacter,
        amount: int,
        *,
        reason: str = "",
    ):
        _(
            """`<target>` - A discord User with character
            `<amount>` - The amount of XP to generate, can be negative
            `[reason]` - The reason this action was done, defaults to the command message link

            Generates a set amount of XP for a user.

            Only Game Masters can use this command."""
        )

        await self.bot.pool.execute(
            'UPDATE profile SET "xp"="xp"+$1 WHERE "user"=$2;', amount, target.id
        )

        with handle_message_parameters(
            content="**{gm}** gave **{amount}** XP to **{target}**.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                amount=amount,
                target=target,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(
            _("Successfully gave **{amount}** XP to **{target}**.").format(
                amount=amount, target=target
            )
        )

    @is_gm()
    @commands.command(hidden=True, brief=_("Wipe someone's donation perks."))
    @locale_doc
    async def gmwipeperks(self, ctx, target: UserWithCharacter, *, reason: str = ""):
        _(
            """`<target>` - A discord User with character
            `[reason]` - The reason this action was done, defaults to the command message link

            Wipe a user's donation perks. This will:
              - set their background to the default
              - set both their classes to No Class
              - reverts all items to their original type and name
              - sets their guild's member limit to 50

            Only Game Masters can use this command."""
        )

        async with self.bot.pool.acquire() as conn:
            await conn.execute(
                'UPDATE profile SET "background"=$1, "class"=$2 WHERE "user"=$3;',
                "0",
                ["No Class", "No Class"],
                target.id,
            )
            await conn.execute(
                'UPDATE allitems SET "name"=CASE WHEN "original_name" IS NULL THEN'
                ' "name" ELSE "original_name" END, "type"=CASE WHEN "original_type" IS'
                ' NULL THEN "type" ELSE "original_type" END WHERE "owner"=$1;',
                target.id,
            )
            await conn.execute(
                'UPDATE guild SET "memberlimit"=$1 WHERE "leader"=$2;', 50, target.id
            )

        with handle_message_parameters(
            content="**{gm}** reset **{target}**'s donator perks.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                target=target,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(
            _(
                "Successfully reset {target}'s background, class, item names and guild"
                " member limit."
            ).format(target=target)
        )

    @is_gm()
    @commands.command(hidden=True, brief=_("Reset someone's classes"))
    @locale_doc
    async def gmresetclass(self, ctx, target: UserWithCharacter, *, reason: str = ""):
        _(
            """`<target>` - a discord User with character
            `[reason]` - The reason this action was done, defaults to the command message link

            Reset a user's classes to No Class. They can then choose their class again for free.

            Only Game Masters can use this command."""
        )

        await self.bot.pool.execute(
            """UPDATE profile SET "class"='{"No Class", "No Class"}' WHERE "user"=$1;""",
            target.id,
        )

        with handle_message_parameters(
            content="**{gm}** reset **{target}**'s class.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                target=target,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(_("Successfully reset {target}'s class.").format(target=target))

    @is_gm()
    @user_cooldown(604800)  # 7 days
    @commands.command(hidden=True, brief=_("Sign an item"))
    @locale_doc
    async def gmsign(self, ctx, itemid: int, text: str, *, reason: str = ""):
        _(
            """`<itemid>` - the item's ID to sign
            `<text>` - The signature to write, must be less than 50 characters combined with the Game Master's tag. This should be in double quotes if the text has multiple words.
            `[reason]` - The reason this action was done, defaults to the command message link

            Sign an item. The item's signature is visible in a user's inventory.

            Only Game Masters can use this command.
            (This command has a cooldown of 7 days.)"""
        )

        text = f"{text} (signed by {ctx.author})"

        if len(text) > 50:
            await self.bot.reset_cooldown(ctx)
            return await ctx.send(_("Text exceeds 50 characters."))

        await self.bot.pool.execute(
            'UPDATE allitems SET "signature"=$1 WHERE "id"=$2;', text, itemid
        )

        with handle_message_parameters(
            content="**{gm}** signed {itemid} with *{text}*.\n\nReason: *{reason}*".format(
                gm=ctx.author,
                itemid=itemid,
                text=text,
                reason=reason[:1000] or f"<{ctx.message.jump_url}>",
            )
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        await ctx.send(_("Item successfully signed."))

    @is_gm()
    @commands.command(hidden=True, brief=_("Start an auction"))
    @locale_doc
    async def gmauction(self, ctx, *, item: str):
        _(
            """`<item>` - a description of what is being auctioned

            Starts an auction on the support server. Users are able to bid. The auction timeframe extends by 30 minutes if users keep betting.
            The auction ends when no user bids in a 30 minute timeframe.

            The item is not given automatically and the needs to be given manually.

            Only Game Masters can use this command."""
        )

        if self.top_auction is not None:
            return await ctx.send(_("There's still an auction running."))

        try:
            channel = discord.utils.get(
                self.bot.get_guild(self.bot.config.game.support_server_id).channels,
                name="auctions",
            )
        except AttributeError:
            return await ctx.send(_("Auctions channel wasn't found."))

        await channel.send(
            f"{ctx.author.mention} started auction on **{item}**! Please use"
            f" `{ctx.clean_prefix}bid amount` to raise the bid. If no more bids are sent"
            " within a 30 minute timeframe, the auction is over."
        )

        self.top_auction = (ctx.author, 0)
        timer = 60 * 30
        self.auction_entry = asyncio.Event()

        try:
            while True:
                async with asyncio.timeout(timer):
                    await self.auction_entry.wait()
                    self.auction_entry.clear()
        except asyncio.TimeoutError:
            pass

        await channel.send(
            f"**{item}** sold to {self.top_auction[0].mention} for"
            f" **${self.top_auction[1]}**!"
        )

        self.top_auction = None
        self.auction_entry = None

    @has_char()
    @commands.command(hidden=True, brief=_("Bid on an auction"))
    @locale_doc
    async def bid(self, ctx, amount: IntGreaterThan(0)):
        _(
            """`<amount>` - the amount of money to bid, must be higher than the current highest bid

            Bid on an ongoing auction.

            The amount is removed from you as soon as you bid and given back if someone outbids you. This is to prevent bidding impossibly high and then not paying up."""
        )
        if self.top_auction is None:
            return await ctx.send(_("No auction running."))

        if amount <= self.top_auction[1]:
            return await ctx.send(_("Bid too low."))

        if ctx.character_data["money"] < amount:
            return await ctx.send(_("You are too poor."))

        async with self.bot.pool.acquire() as conn:
            await conn.execute(
                'UPDATE profile SET "money"="money"+$1 WHERE "user"=$2;',
                self.top_auction[1],
                self.top_auction[0].id,
            )
            await self.bot.log_transaction(
                ctx,
                from_=1,
                to=self.top_auction[0].id,
                subject="bid",
                data={"Amount": self.top_auction[1]},
                conn=conn,
            )
            self.top_auction = (ctx.author, amount)
            self.auction_entry.set()
            await conn.execute(
                'UPDATE profile SET "money"="money"-$1 WHERE "user"=$2;',
                amount,
                ctx.author.id,
            )
            await self.bot.log_transaction(
                ctx,
                from_=ctx.author.id,
                to=2,
                subject="bid",
                data={"Amount": amount},
                conn=conn,
            )

        await ctx.send(_("Bid submitted."))

        channel = discord.utils.get(
            self.bot.get_guild(self.bot.config.game.support_server_id).channels,
            name="auctions",
        )

        await channel.send(
            f"**{ctx.author.mention}** bids **${amount}**! Check above for what's being"
            " auctioned."
        )

    @is_gm()
    @commands.command(
        aliases=["gmcd", "gmsetcd"], hidden=True, brief=_("Set a cooldown")
    )
    @locale_doc
    async def gmsetcooldown(
        self,
        ctx,
        user: discord.User | int,
        command: str,
        *,
        reason: str = "",
    ):
        _(
            """`<user>` - A discord User or their User ID
            `<command>` - the command which the cooldown is being set for (subcommands in double quotes, i.e. "guild create")
            `[reason]` - The reason this action was done, defaults to the command message link

            Reset a cooldown for a user and commmand.

            Only Game Masters can use this command."""
        )

        if not isinstance(user, int):
            user_id = user.id
        else:
            user_id = user

        result = await self.bot.redis.execute_command("DEL", f"cd:{user_id}:{command}")

        if result == 1:
            with handle_message_parameters(
                content="**{gm}** reset **{user}**'s cooldown for the {command} command.\n\nReason: *{reason}*".format(
                    gm=ctx.author,
                    user=user,
                    command=command,
                    reason=reason[:1000] or f"<{ctx.message.jump_url}>",
                )
            ) as params:
                await self.bot.http.send_message(
                    self.bot.config.game.gm_log_channel,
                    params=params,
                )

            await ctx.send(_("The cooldown has been updated!"))
        else:
            await ctx.send(
                _(
                    "Cooldown setting unsuccessful (maybe you mistyped the command name"
                    " or there is no cooldown for the user?)."
                )
            )

    @is_gm()
    @commands.command(
        aliases=["fcd", "clearcd", "gmfcd"],
        hidden=True,
        brief=_("Force-remove cooldowns"),
    )
    @locale_doc
    async def forcecd(
        self, ctx, user: Optional[discord.User] = None, command: str = None
    ):
        _(
            """`[user]` - A discord User; defaults to yourself
            `[command]` - Command (or alias) to clear; defaults to ALL of the user's cooldowns

            Quickly remove cooldowns, no reason needed.
            Examples: `fcd` (clear all of yours), `fcd rb` (clear your raidbattle),
            `fcd @user` (clear all of theirs), `fcd @user raidbattle`.

            Only Game Masters can use this command."""
        )
        target = user or ctx.author

        if command is None:
            keys = await self.bot.redis.execute_command("KEYS", f"cd:{target.id}:*")
            removed = 0
            for key in keys:
                removed += await self.bot.redis.execute_command("DEL", key)
            if removed:
                return await ctx.send(
                    f"Removed **{removed}** cooldown(s) for **{target}**."
                )
            return await ctx.send(f"**{target}** has no cooldowns.")

        # resolve aliases (rb -> raidbattle); fall back to the raw text for subcommands
        cmd_obj = self.bot.get_command(command)
        cmd_name = cmd_obj.qualified_name if cmd_obj else command
        removed = await self.bot.redis.execute_command(
            "DEL", f"cd:{target.id}:{cmd_name}"
        )
        if removed:
            await ctx.send(f"Removed **{target}**'s cooldown for `{cmd_name}`.")
        else:
            await ctx.send(f"**{target}** has no cooldown on `{cmd_name}`.")

    @is_gm()
    @commands.command(
        aliases=["godassign", "assigngod"],
        brief="Assign an existing God to a player.",
    )
    async def gmgodassign(self, ctx, user: UserWithCharacter, *, god_name: str):
        """Assign an existing God identity to a player.

        Usage: gmgodassign <player> <god name>
        The God keeps its followers, weekly luck range, God Monster and raid identity.
        The appointed player becomes the God and is removed from their previous following.
        """
        god = next(
            (g for g in self.bot.config.gods if g["name"].casefold() == god_name.strip().casefold()),
            None,
        )
        if god is None:
            return await ctx.send(f"No God called **{god_name}**. Create it first with the owner God-management command.")

        current_owner = int(god["user"])
        placeholder_floor = 900_000_000_000_000_000
        if current_owner < placeholder_floor and current_owner != user.id:
            return await ctx.send(
                f"**{god['name']}** is already assigned to <@{current_owner}>. "
                "Unassign that player first."
            )

        other_god = next(
            (g for g in self.bot.config.gods if int(g["user"]) == user.id and g["name"].casefold() != god["name"].casefold()),
            None,
        )
        if other_god:
            return await ctx.send(
                f"{user.mention} is already the God **{other_god['name']}**. "
                "Unassign them from that God first."
            )
        if current_owner == user.id:
            return await ctx.send(f"{user.mention} is already the player-God of **{god['name']}**.")

        gods = [
            {**g, "user": user.id} if g["name"].casefold() == god["name"].casefold() else g
            for g in self.bot.config.gods
        ]
        save_gods(gods)
        self.bot.config.gods = gods
        self.bot.gods = {int(g["user"]): g for g in gods}

        # A God does not follow their own or another God; preserve the God identity's followers.
        await self.bot.pool.execute(
            'UPDATE profile SET "god"=NULL, "favor"=0 WHERE "user"=$1;',
            user.id,
        )
        await ctx.send(
            f"👑 {user.mention} is now the player-God **{god['name']}**. "
            "Existing followers, weekly Luck range, God Monster and God Raid identity were preserved."
        )

    @is_gm()
    @commands.command(
        aliases=["godunassign", "unassigngod"],
        brief="Remove the player assigned to a God without deleting the God.",
    )
    async def gmgodunassign(self, ctx, *, god_name: str):
        """Unassign a God player while preserving the God and all its data.

        Usage: gmgodunassign <god name>
        """
        god = next(
            (g for g in self.bot.config.gods if g["name"].casefold() == god_name.strip().casefold()),
            None,
        )
        if god is None:
            return await ctx.send(f"No God called **{god_name}**.")
        placeholder_floor = 900_000_000_000_000_000
        if int(god["user"]) >= placeholder_floor:
            return await ctx.send(f"**{god['name']}** is not currently assigned to a player.")

        used = {int(g["user"]) for g in self.bot.config.gods}
        placeholder_id = 900_000_000_000_000_001
        while placeholder_id in used:
            placeholder_id += 1
        player_id = int(god["user"])
        gods = [
            {**g, "user": placeholder_id} if g["name"].casefold() == god["name"].casefold() else g
            for g in self.bot.config.gods
        ]
        save_gods(gods)
        self.bot.config.gods = gods
        self.bot.gods = {int(g["user"]): g for g in gods}
        await ctx.send(
            f"<@{player_id}> is no longer the player-God of **{god['name']}**. "
            "The God, followers, Luck range, monster and raid identity remain."
        )

    @is_gm()
    @commands.command(
        aliases=["godmonsterlink", "linkgodmonster"],
        brief="Tie an existing God Monster to a God.",
    )
    async def gmgodmonsterassign(self, ctx, god_name: str, *, monster_name: str):
        """Tie an existing God Monster to an existing God identity.

        Usage: gmgodmonsterassign "God Name" "Monster Name"
        The monster, its rewards and its trading history remain intact.
        Each God can have only one registered monster.
        """
        god = next(
            (g for g in self.bot.config.gods if g["name"].casefold() == god_name.strip().casefold()),
            None,
        )
        if god is None:
            return await ctx.send(f"No God called **{god_name}**.")
        monster_name = monster_name.strip()
        if len(monster_name) >= 2 and monster_name[0] == monster_name[-1] and monster_name[0] in {"\"", "'"}:
            monster_name = monster_name[1:-1].strip()
        monsters = load_god_monsters()
        monster = next(
            (m for m in monsters if m["name"].casefold() == monster_name.casefold()),
            None,
        )
        if monster is None:
            return await ctx.send(f"No God Monster called **{monster_name}**.")
        already_linked = next(
            (m for m in monsters if m is not monster and m["god"].casefold() == god["name"].casefold()),
            None,
        )
        if already_linked:
            return await ctx.send(
                f"**{god['name']}** already has **{already_linked['name']}**. "
                "Unlink or reassign that monster first."
            )
        previous_god = monster["god"]
        monster["god"] = god["name"]
        save_god_monsters(monsters)
        await ctx.send(
            f"Linked **{monster['name']}** to **{god['name']}** "
            f"(previously linked to **{previous_god}**). Its rewards and monster settings were preserved."
        )

    @is_gm()
    @commands.command(
        aliases=["gmml", "gmluck", "godluckroll", "gmgodluckroll"],
        brief=_("Run the weekly God luck update for all followers"),
    )
    @locale_doc
    async def gmmakeluck(self, ctx) -> None:
        _(
            """Sets the luck for all gods to a random value and give bonus luck to the top 25 followers.

            Only Game Masters can use this command."""
        )

        text_collection = ["**This week's luck has been decided:**\n"]
        all_ids = []
        async with self.bot.pool.acquire() as conn:
            for god in self.bot.config.gods:
                luck = (
                    random.randint(
                        round(god["boundary_low"] * 100),
                        round(god["boundary_high"] * 100),
                    )
                    / 100
                )
                ids = await conn.fetch(
                    'UPDATE profile SET "luck"=round($1, 2) WHERE "god"=$2 RETURNING'
                    ' "user";',
                    luck,
                    god["name"],
                )
                all_ids.extend([u["user"] for u in ids])
                top_followers = [
                    u["user"]
                    for u in await conn.fetch(
                        'SELECT "user" FROM profile WHERE "god"=$1 ORDER BY "favor"'
                        " DESC LIMIT 25;",
                        god["name"],
                    )
                ]
                await conn.execute(
                    'UPDATE profile SET "luck"=CASE WHEN "luck"+round($1, 2)>=2.0 THEN'
                    ' 2.0 ELSE "luck"+round($1, 2) END WHERE "user"=ANY($2);',
                    0.5,
                    top_followers[:5],
                )
                await conn.execute(
                    'UPDATE profile SET "luck"=CASE WHEN "luck"+round($1, 2)>=2.0 THEN'
                    ' 2.0 ELSE "luck"+round($1, 2) END WHERE "user"=ANY($2);',
                    0.4,
                    top_followers[5:10],
                )
                await conn.execute(
                    'UPDATE profile SET "luck"=CASE WHEN "luck"+round($1, 2)>=2.0 THEN'
                    ' 2.0 ELSE "luck"+round($1, 2) END WHERE "user"=ANY($2);',
                    0.3,
                    top_followers[10:15],
                )
                await conn.execute(
                    'UPDATE profile SET "luck"=CASE WHEN "luck"+round($1, 2)>=2.0 THEN'
                    ' 2.0 ELSE "luck"+round($1, 2) END WHERE "user"=ANY($2);',
                    0.2,
                    top_followers[15:20],
                )
                await conn.execute(
                    'UPDATE profile SET "luck"=CASE WHEN "luck"+round($1, 2)>=2.0 THEN'
                    ' 2.0 ELSE "luck"+round($1, 2) END WHERE "user"=ANY($2);',
                    0.1,
                    top_followers[20:25],
                )
                text_collection.append(f"{god['name']} set to {luck}.")

            await conn.execute('UPDATE profile SET "favor"=0 WHERE "god" IS NOT NULL;')
            text_collection.append("Godless set to 1.0")
            ids = await conn.fetch(
                'UPDATE profile SET "luck"=1.0 WHERE "god" IS NULL RETURNING "user";'
            )
            all_ids.extend([u["user"] for u in ids])

        with handle_message_parameters(
            content=f"**{ctx.author}** updated the global luck"
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.gm_log_channel,
                params=params,
            )

        try:
            msg = await ctx.send("\n".join(text_collection))
            await msg.publish()
        except (discord.Forbidden, discord.HTTPException):
            pass



    @is_gm()
    @commands.command(aliases=["godluck"], brief="Set the current luck for a god's followers")
    @locale_doc
    async def gmgodluck(self, ctx, name: str, luck: float):
        """`<name>` an existing god and `<luck>` the immediate luck value (0.1-3.0).

        Sets the current luck for every player following that god. This does not change
        the god's weekly luck range; the next global luck update may replace this value.
        Use quotes around god names containing spaces.

        Only configured Game Masters can use this command.
        """
        god = next(
            (g for g in self.bot.config.gods if g["name"].lower() == name.strip().lower()),
            None,
        )
        if god is None:
            return await ctx.send(f"No god called **{name}**.")
        if not 0.1 <= luck <= 3.0:
            return await ctx.send("Luck must be between 0.10 and 3.00.")
        luck = round(luck, 2)
        users = await self.bot.pool.fetch(
            'UPDATE profile SET "luck"=$1 WHERE "god"=$2 RETURNING "user";',
            luck,
            god["name"],
        )
        await ctx.send(
            f"Set **{god['name']}** follower luck to **{luck:.2f}** for {len(users)} player(s). "
            "This does not change the god's weekly luck range."
        )
        with handle_message_parameters(
            content=f"**{ctx.author}** set {god['name']} follower luck to {luck:.2f} ({len(users)} follower(s))."
        ) as params:
            await self.bot.http.send_message(self.bot.config.game.gm_log_channel, params=params)

    @is_gm()
    @commands.group(name="gmcity", invoke_without_command=True)
    async def gmcity(self, ctx):
        """Manage BottyRPG cities. GM only."""
        await ctx.send(
            "GM city commands: `gmcity create`, `delete`, `tier`, `slots`, "
            "`info`, `list`, `owner`, `building`, and `buff`."
        )

    @gmcity.command(name="create")
    @is_gm()
    async def gmcity_create(
        self, ctx, name: str, tier: int, owner_id: int = 1, slots: Optional[int] = None
    ):
        """Create a city: gmcity create <name> <tier> [owner_guild_id] [slots]."""
        name = name.strip().title()
        if not name or len(name) > 25 or tier not in range(1, 5):
            return await ctx.send("City name must be 1-25 characters and tier must be 1-4.")
        slots_custom = slots is not None
        slots = tier if slots is None else slots
        if not 0 <= slots <= 4:
            return await ctx.send("Slots must be between 0 and 4.")
        guild_exists = await self.bot.pool.fetchval(
            'SELECT EXISTS(SELECT 1 FROM guild WHERE "id"=$1);', owner_id
        )
        if not guild_exists:
            return await ctx.send("That owner guild ID does not exist.")
        try:
            await self.bot.pool.execute(
                'INSERT INTO city ("name", "owner", "tier", "building_slots", "building_slots_custom") '
                'VALUES ($1, $2, $3, $4, $5);',
                name, owner_id, tier, slots, slots_custom
            )
        except UniqueViolationError:
            return await ctx.send("A city with that name already exists.")
        await ctx.send(f"Created **{name}** (Tier {tier}, {slots} building slots).")

    @gmcity.command(name="delete")
    @is_gm()
    async def gmcity_delete(self, ctx, *, name: str):
        """Delete a city and its defenses/buffs."""
        name = name.strip().title()
        exists = await self.bot.pool.fetchval('SELECT EXISTS(SELECT 1 FROM city WHERE "name"=$1);', name)
        if not exists:
            return await ctx.send("City not found.")
        if not await ctx.confirm(f"Delete **{name}**? This also deletes its defenses and temporary buffs."):
            return
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute('DELETE FROM defenses WHERE "city"=$1;', name)
                await conn.execute('DELETE FROM city_buffs WHERE "city"=$1;', name)
                await conn.execute('DELETE FROM city WHERE "name"=$1;', name)
        await ctx.send(f"Deleted **{name}**.")

    @gmcity.command(name="tier")
    @is_gm()
    async def gmcity_tier(self, ctx, name: str, tier: int):
        """Set a city's tier; default slots follow tier unless manually overridden."""
        name = name.strip().title()
        if tier not in range(1, 5):
            return await ctx.send("Tier must be between 1 and 4.")
        city = await self.bot.pool.fetchrow('SELECT "tier", "building_slots", "building_slots_custom" FROM city WHERE "name"=$1;', name)
        if not city:
            return await ctx.send("City not found.")
        slots = city["building_slots"]
        used = await self.bot.pool.fetchval(
            'SELECT COUNT(*) FROM (SELECT thief_building AS level FROM city WHERE "name"=$1 '
            'UNION ALL SELECT raid_building FROM city WHERE "name"=$1 '
            'UNION ALL SELECT trade_building FROM city WHERE "name"=$1 '
            'UNION ALL SELECT adventure_building FROM city WHERE "name"=$1) b WHERE level>0;',
            name
        )
        new_slots = slots if city["building_slots_custom"] else tier
        if new_slots < used:
            return await ctx.send(f"Cannot lower tier: {used} buildings are constructed. Demolish buildings or adjust slots first.")
        await self.bot.pool.execute(
            'UPDATE city SET "tier"=$1, "building_slots"=$2 WHERE "name"=$3;',
            tier, new_slots, name
        )
        await ctx.send(f"Updated **{name}** to Tier {tier} with {new_slots} slots.")

    @gmcity.command(name="slots")
    @is_gm()
    async def gmcity_slots(self, ctx, name: str, slots: int):
        """Override a city's construction slot count (0-4)."""
        name = name.strip().title()
        if not 0 <= slots <= 4:
            return await ctx.send("Slots must be between 0 and 4.")
        city = await self.bot.pool.fetchrow('SELECT * FROM city WHERE "name"=$1;', name)
        if not city:
            return await ctx.send("City not found.")
        used = sum(1 for b in ("thief", "raid", "trade", "adventure") if city[f"{b}_building"] > 0)
        if slots < used:
            return await ctx.send(f"Cannot set {slots} slots: {used} buildings are currently constructed.")
        await self.bot.pool.execute('UPDATE city SET "building_slots"=$1, "building_slots_custom"=TRUE WHERE "name"=$2;', slots, name)
        await ctx.send(f"**{name}** now has {slots} construction slots.")

    @gmcity.command(name="info")
    @is_gm()
    async def gmcity_info(self, ctx, *, name: str):
        name = name.strip().title()
        city = await self.bot.pool.fetchrow('SELECT c.*, g."name" AS owner_name FROM city c JOIN guild g ON g."id"=c."owner" WHERE c."name"=$1;', name)
        if not city:
            return await ctx.send("City not found.")
        buildings = ", ".join(f"{b}: Lv.{city[f'{b}_building']}" for b in ("thief", "raid", "trade", "adventure") if city[f"{b}_building"] > 0) or "None"
        await ctx.send(
            f"**{city['name']}** — Tier {city['tier']} | Slots {city['building_slots']}\n"
            f"Owner: {city['owner_name']} (`{city['owner']}`)\nBuildings: {buildings}"
        )

    @gmcity.command(name="list")
    @is_gm()
    async def gmcity_list(self, ctx):
        rows = await self.bot.pool.fetch(
            'SELECT c."name", c."tier", c."building_slots", g."name" AS owner_name '
            'FROM city c JOIN guild g ON g."id"=c."owner" ORDER BY c."tier" DESC, c."name";'
        )
        if not rows:
            return await ctx.send("No cities are configured.")
        lines = [f"**{r['name']}** — T{r['tier']} · {r['building_slots']} slots · {r['owner_name']}" for r in rows]
        await ctx.send("\n".join(lines)[:1900])

    @gmcity.command(name="owner")
    @is_gm()
    async def gmcity_owner(self, ctx, name: str, owner_id: int):
        """Transfer a city; all building levels reset on ownership change."""
        name = name.strip().title()
        exists = await self.bot.pool.fetchval('SELECT EXISTS(SELECT 1 FROM city WHERE "name"=$1);', name)
        owner_exists = await self.bot.pool.fetchval('SELECT EXISTS(SELECT 1 FROM guild WHERE "id"=$1);', owner_id)
        if not exists:
            return await ctx.send("City not found.")
        if not owner_exists:
            return await ctx.send("That owner guild ID does not exist.")
        if not await ctx.confirm(f"Transfer **{name}** to guild `{owner_id}`? All four building levels will reset to 0."):
            return
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    'UPDATE city SET "owner"=$1, thief_building=0, raid_building=0, '
                    'trade_building=0, adventure_building=0 WHERE "name"=$2;',
                    owner_id, name
                )
                await conn.execute('DELETE FROM city_buffs WHERE "city"=$1;', name)
                await conn.execute('DELETE FROM defenses WHERE "city"=$1;', name)
        await ctx.send(f"Transferred **{name}**. Buildings, temporary buffs and defenses were reset.")

    @gmcity.group(name="building", invoke_without_command=True)
    @is_gm()
    async def gmcity_building(self, ctx):
        await ctx.send("Use `gmcity building add|remove|level <city> <type> [level]`.")

    @gmcity_building.command(name="add")
    @is_gm()
    async def gmcity_building_add(self, ctx, name: str, building: str):
        name, building = name.strip().title(), building.lower()
        if building not in ("thief", "raid", "trade", "adventure"):
            return await ctx.send("Building must be thief, raid, trade, or adventure.")
        city = await self.bot.pool.fetchrow('SELECT * FROM city WHERE "name"=$1;', name)
        if not city:
            return await ctx.send("City not found.")
        if city[f"{building}_building"] > 0:
            return await ctx.send("That building is already constructed.")
        used = sum(1 for b in ("thief", "raid", "trade", "adventure") if city[f"{b}_building"] > 0)
        if used >= city["building_slots"]:
            return await ctx.send(f"No free slots ({used}/{city['building_slots']}). Increase slots first if intended.")
        await self.bot.pool.execute(f'UPDATE city SET "{building}_building"=1 WHERE "name"=$1;', name)
        await ctx.send(f"Constructed **{building}** in **{name}** at level 1.")

    @gmcity_building.command(name="remove")
    @is_gm()
    async def gmcity_building_remove(self, ctx, name: str, building: str):
        name, building = name.strip().title(), building.lower()
        if building not in ("thief", "raid", "trade", "adventure"):
            return await ctx.send("Invalid building type.")
        result = await self.bot.pool.execute(f'UPDATE city SET "{building}_building"=0 WHERE "name"=$1 AND "{building}_building">0;', name)
        if result.endswith("0"):
            return await ctx.send("City or constructed building not found.")
        await ctx.send(f"Demolished **{building}** in **{name}**.")

    @gmcity_building.command(name="level")
    @is_gm()
    async def gmcity_building_level(self, ctx, name: str, building: str, level: int):
        name, building = name.strip().title(), building.lower()
        if building not in ("thief", "raid", "trade", "adventure") or not 0 <= level <= 10:
            return await ctx.send("Use a valid building type and level 0-10.")
        city = await self.bot.pool.fetchrow('SELECT * FROM city WHERE "name"=$1;', name)
        if not city:
            return await ctx.send("City not found.")
        if level > 0 and city[f"{building}_building"] == 0:
            used = sum(1 for b in ("thief", "raid", "trade", "adventure") if city[f"{b}_building"] > 0)
            if used >= city["building_slots"]:
                return await ctx.send(f"No free construction slot ({used}/{city['building_slots']}). Increase slots first.")
        await self.bot.pool.execute(
            f'UPDATE city SET "{building}_building"=$1 WHERE "name"=$2;', level, name
        )
        await ctx.send(f"Set **{name}** {building} building to level {level}.")

    @gmcity.group(name="buff", invoke_without_command=True)
    @is_gm()
    async def gmcity_buff(self, ctx):
        await ctx.send("Use `gmcity buff add <city> <type> <strength> <minutes>` or `gmcity buff remove <buff_id>`.")

    @gmcity_buff.command(name="add")
    @is_gm()
    async def gmcity_buff_add(self, ctx, name: str, buff_type: str, strength: float, minutes: int):
        """Add a timed percentage buff; minutes must be positive."""
        name = name.strip().title()
        buff_type = buff_type.lower()
        if buff_type not in ("thief", "raid", "trade", "adventure"):
            return await ctx.send("Buff type must be thief, raid, trade, or adventure.")
        if strength <= 0 or strength > 500 or minutes <= 0 or minutes > 10080:
            return await ctx.send("Strength must be >0 and <=500; duration must be 1-10080 minutes.")
        exists = await self.bot.pool.fetchval('SELECT EXISTS(SELECT 1 FROM city WHERE "name"=$1);', name)
        if not exists:
            return await ctx.send("City not found.")
        buff_id = await self.bot.pool.fetchval(
            'INSERT INTO city_buffs ("city", buff_type, strength, started_at, expires_at, source) '
            "VALUES ($1, $2, $3, NOW(), NOW() + ($4 * INTERVAL '1 minute'), $5) RETURNING id;",
            name, buff_type, strength, minutes, f"GM:{ctx.author.id}"
        )
        await ctx.send(f"Added buff `#{buff_id}` to **{name}**: `{buff_type}` +{strength:g}% for {minutes} minutes.")

    @gmcity_buff.command(name="remove")
    @is_gm()
    async def gmcity_buff_remove(self, ctx, buff_id: int):
        result = await self.bot.pool.execute('DELETE FROM city_buffs WHERE id=$1;', buff_id)
        if result.endswith("0"):
            return await ctx.send("Buff not found.")
        await ctx.send(f"Removed temporary buff `#{buff_id}`.")


async def setup(bot):
    await bot.add_cog(GameMaster(bot))
