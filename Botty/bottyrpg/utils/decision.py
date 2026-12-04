"""Reusable participant-only, one-response Discord decision buttons."""
from __future__ import annotations

import discord


class DecisionView(discord.ui.View):
    """Require each listed participant to accept; any decline ends the decision."""

    def __init__(self, users, timeout: float = 60):
        super().__init__(timeout=timeout)
        self.allowed_ids = {user.id for user in users}
        self.responses: dict[int, bool] = {}
        self.result: bool | None = None
        self.message: discord.Message | None = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id not in self.allowed_ids:
            await interaction.response.send_message(
                "You are not a participant in this decision.", ephemeral=True
            )
            return False
        if interaction.user.id in self.responses:
            await interaction.response.send_message(
                "You have already made your choice.", ephemeral=True
            )
            return False
        return True

    async def choose(self, interaction: discord.Interaction, accepted: bool) -> None:
        self.responses[interaction.user.id] = accepted
        await interaction.response.send_message(
            "Your choice has been recorded.", ephemeral=True
        )
        if not accepted:
            self.result = False
            self.stop()
        elif self.allowed_ids.issubset(self.responses):
            self.result = True
            self.stop()
        if self.is_finished():
            for child in self.children:
                child.disabled = True
            if self.message is not None:
                try:
                    await self.message.edit(view=self)
                except discord.HTTPException:
                    pass

    @discord.ui.button(label="Accept", style=discord.ButtonStyle.success, emoji="✅")
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.choose(interaction, True)

    @discord.ui.button(label="Decline", style=discord.ButtonStyle.danger, emoji="❌")
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.choose(interaction, False)

    async def on_timeout(self) -> None:
        self.result = None
        for child in self.children:
            child.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass
