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
from datetime import timedelta

import discord

from asyncpg import UniqueViolationError
from discord.ext import commands
from discord.http import handle_message_parameters

from bottyrpg.classes.bot import Bot
from bottyrpg.utils.checks import has_open_help_request, is_supporter
from bottyrpg.utils.i18n import _, locale_doc


def chunks(iterable, size):
    """Yield successive n-sized chunks from an iterable."""
    for i in range(0, len(iterable), size):
        yield iterable[i : i + size]


class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(aliases=["commands", "cmds"], brief=_("View the command list"))
    @locale_doc
    async def documentation(self, ctx):
        _("""Sends a link to the official documentation.""")
        await ctx.send(
            _(
                "<:blackcheck:441826948919066625> **Check {url} for a list of"
                " commands**"
            ).format(url=f"{self.bot.BASE_URL}/commands")
        )

    @commands.command(aliases=["faq"], brief=_("View the tutorial"))
    @locale_doc
    async def tutorial(self, ctx):
        _("""Link to the bot tutorial and FAQ.""")
        await ctx.send(
            _(
                "<:blackcheck:441826948919066625> **Check {url} for a tutorial and"
                " FAQ**"
            ).format(url=f"{self.bot.BASE_URL}/tutorial")
        )

    @is_supporter()
    @commands.command(brief=_("Allow someone/-thing to use helpme again"))
    @locale_doc
    async def unbanfromhelpme(self, ctx, thing_to_unban: discord.User | int):
        _(
            """`<thing_to_unban>` - A discord User, their User ID, or a server ID

            Unbans a previously banned user/server from using the `{prefix}helpme` command.

            Only Support Team Members can use this command."""
        )
        if isinstance(thing_to_unban, discord.User):
            id = thing_to_unban.id
        else:
            id = thing_to_unban
            thing_to_unban = self.bot.get_guild(id)
        await self.bot.pool.execute('DELETE FROM helpme WHERE "id"=$1;', id)
        await ctx.send(
            _("{thing} has been unbanned for the helpme command :ok_hand:").format(
                thing=thing_to_unban.name
            )
        )

    @is_supporter()
    @commands.command(brief=_("Ban someone/-thing from using helpme"))
    @locale_doc
    async def banfromhelpme(self, ctx, thing_to_ban: discord.User | int):
        _(
            """`<thing_to_ban>` - A discord User, their User ID, or a server ID

            Bans a user/server from using the `{prefix}helpme` command.

            Only Support Team Members can use this command."""
        )
        id = thing_to_ban.id if isinstance(thing_to_ban, discord.User) else thing_to_ban
        try:
            await self.bot.pool.execute('INSERT INTO helpme ("id") VALUES ($1);', id)
        except UniqueViolationError:
            return await ctx.send(_("Error... Maybe they're already banned?"))
        await ctx.send(_("They have been banned for the helpme command :ok_hand:"))

    @commands.guild_only()
    @commands.group(
        invoke_without_command=True, brief=_("Ask our Support Team for help")
    )
    @locale_doc
    async def helpme(self, ctx, *, text: str):
        _(
            """`<text>` - The text to describe the question or the issue you are having

            Ask our support team for help, allowing them to join your server and help you personally.
            If they do not join within 48 hours, you may use the helpme command again.

            Make sure the bot has permissions to create instant invites.
            English is preferred."""
        )
        if (
            cd := await self.bot.redis.execute_command("TTL", f"helpme:{ctx.guild.id}")
        ) != -2:
            time = timedelta(seconds=cd)
            return await ctx.send(
                _(
                    "You server already has a helpme request open! Please wait until"
                    " the support team gets to you or wait {time} to try again. "
                ).format(time=time)
            )
        blocked = await self.bot.pool.fetchrow(
            'SELECT * FROM helpme WHERE "id"=$1 OR "id"=$2;',
            ctx.guild.id,
            ctx.author.id,
        )
        if blocked:
            return await ctx.send(
                _("You or your server has been blacklisted for some reason.")
            )

        if not await ctx.confirm(
            _(
                "Are you sure? This will notify our support team and allow them to join"
                " the server."
            )
        ):
            return

        try:
            inv = await ctx.channel.create_invite()
        except discord.Forbidden:
            return await ctx.send(_("Error when creating Invite."))
        em = discord.Embed(title="Help Request", colour=0xFF0000)
        em.add_field(name="Requested by", value=f"{ctx.author}")
        em.add_field(name="Requested in server", value=f"{ctx.guild.name}")
        em.add_field(name="Requested in channel", value=f"#{ctx.channel}")
        em.add_field(name="Content", value=text)
        em.add_field(name="Invite", value=inv)
        em.set_footer(text=f"Server ID: {ctx.guild.id}")

        with handle_message_parameters(embed=em) as params:
            message = await self.bot.http.send_message(
                self.bot.config.game.helpme_channel, params=params
            )
        await self.bot.redis.execute_command(
            "SET",
            f"helpme:{ctx.guild.id}",
            message["id"],
            "EX",
            172800,  # 48 hours
        )
        await ctx.send(
            _("Support team has been notified and will join as soon as possible!")
        )

    @is_supporter()
    @helpme.command(hidden=True, brief=_("Finish the helpme request"))
    @locale_doc
    async def finish(self, ctx, guild_id: int):
        _(
            """`<guild_id>` - The server ID of the requesting server

            Clear a server's helpme cooldown. If this is not done, they will be on cooldown for 48 hours."""
        )
        await self.bot.redis.execute_command("DEL", f"helpme:{guild_id}")
        await ctx.send("Clear!", delete_after=5)

    @has_open_help_request()
    @helpme.command(aliases=["correct"], brief=_("Change your helpme text"))
    @locale_doc
    async def edit(self, ctx, *, new_text: str):
        _(
            """`<new_text>` - The new text to use in your helpme request

            Edit the text on your open helpme request. Our Support Team will see the new text right away.

            You can only use this command if your server has an open helpme request."""
        )
        message = await self.bot.http.get_message(
            self.bot.config.game.helpme_channel, ctx.helpme
        )
        inv = discord.utils.find(
            lambda f: f["name"] == "Invite", message["embeds"][0]["fields"]
        )["value"]
        old_text = discord.utils.find(
            lambda f: f["name"] == "Content", message["embeds"][0]["fields"]
        )["value"]

        em = discord.Embed(title="Help Request", colour=0xFF0000)
        em.add_field(name="Requested by", value=f"{ctx.author}")
        em.add_field(name="Requested in server", value=f"{ctx.guild.name}")
        em.add_field(name="Requested in channel", value=f"#{ctx.channel}")
        em.add_field(name="Content", value=new_text)
        em.add_field(name="Invite", value=inv)
        em.set_footer(text=f"Server ID: {ctx.guild.id}")

        await self.bot.http.edit_message(
            self.bot.config.game.helpme_channel,
            ctx.helpme,
            content=None,
            embed=em.to_dict(),
        )
        await ctx.send(
            _("Successfully changed your helpme text from `{old}` to `{new}`!").format(
                old=old_text, new=new_text
            )
        )

    @has_open_help_request()
    @helpme.command(
        aliases=["revoke", "remove"], brief=_("Cancel your open helpme request")
    )
    @locale_doc
    async def delete(self, ctx):
        _(
            """Cancel your ongoing helpme request. Our Support Team will not join your server.

            You can only use this command if your server has an open helpme request."""
        )
        if not await ctx.confirm(
            _("Are you sure you want to cancel your helpme request?")
        ):
            return await ctx.send(_("Cancelled cancellation."))
        await self.bot.http.delete_message(
            self.bot.config.game.helpme_channel, ctx.helpme
        )
        await self.bot.redis.execute_command("DEL", f"helpme:{ctx.guild.id}")
        with handle_message_parameters(
            content=f"Helpme request for server {ctx.guild} ({ctx.guild.id}) was cancelled by {ctx.author}"
        ) as params:
            await self.bot.http.send_message(
                self.bot.config.game.helpme_channel, params=params
            )
        await ctx.send(_("Your helpme request has been cancelled."))

    @has_open_help_request()
    @helpme.command(brief=_("View your current helpme request"))
    @locale_doc
    async def view(self, ctx):
        _(
            """View how your server's current helpme request looks like to our Support Team.

            You can only use this command if your server has an open helpme request."""
        )
        message = await self.bot.http.get_message(
            self.bot.config.game.helpme_channel, ctx.helpme
        )
        embed = discord.Embed().from_dict(message["embeds"][0])

        await ctx.send(
            _("Your help request is visible to our support team like this:"),
            embed=embed,
        )


async def setup(bot: Bot) -> None:
    # NOTE: the BottyRPG help menu was merged into Botty's unified ``/help``
    # (see botty_help.py), so no HelpCommand is registered here any more.
    await bot.add_cog(Help(bot))
