"""Public information and service health commands."""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from bottyrpg import __version__


class GeneralCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="about", description="Show BottyRPG version and project source.")
    async def about(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title="BottyRPG",
            description="An independently implemented Discord RPG.",
            colour=discord.Colour.blurple(),
        )
        embed.add_field(name="Version", value=__version__)
        embed.add_field(name="Source", value=self.bot.settings.source_url, inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="health", description="Check BottyRPG infrastructure status.")
    async def health(self, interaction: discord.Interaction) -> None:
        services = self.bot.services
        if services is None:
            await interaction.response.send_message("Services are not initialized.", ephemeral=True)
            return
        checks: dict[str, str] = {}
        try:
            await services.postgres.fetchval("SELECT 1")
            checks["PostgreSQL"] = "Online"
        except Exception:
            checks["PostgreSQL"] = "Unavailable"
        try:
            await services.redis.ping()
            checks["Redis"] = "Online"
        except Exception:
            checks["Redis"] = "Unavailable"
        description = "\n".join(f"**{name}:** {status}" for name, status in checks.items())
        colour = discord.Colour.green() if all(v == "Online" for v in checks.values()) else discord.Colour.orange()
        await interaction.response.send_message(
            embed=discord.Embed(title="BottyRPG health", description=description, colour=colour),
            ephemeral=True,
        )
