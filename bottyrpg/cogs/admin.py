"""Owner-only operational commands."""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands


class OwnerOnly(app_commands.CheckFailure):
    """Raised when an interaction is not from a configured bot owner."""


def is_configured_owner():
    async def predicate(interaction: discord.Interaction) -> bool:
        if interaction.user.id in interaction.client.settings.owner_ids:
            return True
        raise OwnerOnly("This command is restricted to configured bot owners.")

    return app_commands.check(predicate)


class AdminCog(commands.GroupCog, group_name="admin", group_description="Owner-only operations."):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="ping", description="Verify the owner command gate.")
    @is_configured_owner()
    async def ping(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message("Owner check passed.", ephemeral=True)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id in self.bot.settings.owner_ids:
            return True
        await interaction.response.send_message(
            "You are not allowed to use this command.", ephemeral=True
        )
        return False
