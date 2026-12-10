"""Discord client construction and application lifecycle."""

from __future__ import annotations

import logging

import discord
from discord.ext import commands

from bottyrpg import __version__
from bottyrpg.cogs.admin import AdminCog
from bottyrpg.cogs.general import GeneralCog
from bottyrpg.core.config import Settings
from bottyrpg.core.services import Services

log = logging.getLogger(__name__)


class BottyRPG(commands.Bot):
    def __init__(self, settings: Settings) -> None:
        intents = discord.Intents.default()
        intents.message_content = False
        intents.members = False
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            allowed_mentions=discord.AllowedMentions.none(),
            help_command=None,
            case_insensitive=True,
        )
        self.settings = settings
        self.services: Services | None = None

    async def setup_hook(self) -> None:
        self.services = await Services.connect(self.settings)
        await self.add_cog(GeneralCog(self))
        await self.add_cog(AdminCog(self))
        await self.tree.sync()
        log.info("BottyRPG %s application commands synced", __version__)

    async def close(self) -> None:
        if self.services is not None:
            await self.services.close()
            self.services = None
        await super().close()


def create_bot(settings: Settings) -> BottyRPG:
    return BottyRPG(settings)
