"""
Original, main Paginator class written by EvieePy
Modified by the BottyRPG Project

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

The MIT License (MIT)
Copyright (c) 2018 EvieePy
Permission is hereby granted, free of charge, to any person obtaining a
copy of this software and associated documentation files (the "Software"),
to deal in the Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, sublicense,
and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:
The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS
OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.
"""
import asyncio

from typing import Any, Generator

import discord

from discord.ext import commands

from bottyrpg.classes.context import Context
from bottyrpg.classes.errors import NoChoice
from bottyrpg.utils.i18n import _


def pager(
    entries: list[Any] | tuple[Any], chunk: int
) -> Generator[list[Any] | tuple[Any, ...], None, None]:
    for x in range(0, len(entries), chunk):
        yield entries[x : x + chunk]


class TextPaginator:
    """Text paginator controlled by Discord buttons (no reaction listener)."""

    def __init__(
        self, ctx: "Context", prefix: str | None = None, suffix: str | None = None
    ) -> None:
        self._paginator = commands.Paginator(
            prefix=prefix, suffix=suffix, max_size=1950
        )
        self.current = 0
        self.message: discord.Message | None = None
        self.ctx = ctx
        self.view: TextPaginatorView | None = None

    @property
    def pages(self) -> list[str]:
        return self._paginator.pages

    @property
    def page_count(self) -> int:
        return len(self.pages)

    async def add_line(self, line: str) -> None:
        if isinstance(line, str):
            self._paginator.add_line(line)
        else:
            for item in line:
                self._paginator.add_line(item)
        self.current = max(0, self.page_count - 1)
        await self.update()

    def render(self) -> str:
        if not self.pages:
            return _("No pages.")
        return self.pages[self.current] + f"\\nPage {self.current + 1} / {self.page_count}"

    async def send(self) -> None:
        if not self.pages:
            self._paginator.add_line("")
        self.view = TextPaginatorView(self, timeout=120)
        self.view.refresh()
        self.message = await self.ctx.send(self.render(), view=self.view)

    async def update(self) -> None:
        if self.message is None:
            return
        if self.view is not None:
            self.view.refresh()
        try:
            await self.message.edit(content=self.render(), view=self.view)
        except discord.NotFound:
            self.message = None


class TextPaginatorView(discord.ui.View):
    def __init__(self, paginator: TextPaginator, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.paginator = paginator

    def refresh(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                if child.custom_id == "textpager:first":
                    child.disabled = self.paginator.current == 0
                elif child.custom_id == "textpager:previous":
                    child.disabled = self.paginator.current == 0
                elif child.custom_id == "textpager:next":
                    child.disabled = self.paginator.current >= self.paginator.page_count - 1
                elif child.custom_id == "textpager:last":
                    child.disabled = self.paginator.current >= self.paginator.page_count - 1

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.paginator.ctx.author.id:
            return True
        await interaction.response.send_message(
            _("This paginator belongs to someone else."), ephemeral=True
        )
        return False

    async def move(self, interaction: discord.Interaction, page: int) -> None:
        self.paginator.current = max(0, min(page, self.paginator.page_count - 1))
        self.refresh()
        await interaction.response.edit_message(
            content=self.paginator.render(), view=self
        )

    @discord.ui.button(label="First", style=discord.ButtonStyle.secondary, custom_id="textpager:first")
    async def first(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.move(interaction, 0)

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.primary, custom_id="textpager:previous")
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.move(interaction, self.paginator.current - 1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary, custom_id="textpager:next")
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.move(interaction, self.paginator.current + 1)

    @discord.ui.button(label="Last", style=discord.ButtonStyle.secondary, custom_id="textpager:last")
    async def last(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.move(interaction, self.paginator.page_count - 1)

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger, custom_id="textpager:stop")
    async def stop_paging(self, interaction: discord.Interaction, button: discord.ui.Button):
        for child in self.children:
            child.disabled = True
        self.stop()
        await interaction.response.edit_message(view=self)

    async def on_timeout(self) -> None:
        for child in self.children:
            child.disabled = True
        if self.paginator.message is not None:
            try:
                await self.paginator.message.edit(view=self)
            except discord.HTTPException:
                pass


class Paginator:
    def __init__(
        self,
        extras: list[discord.Embed] = [],
        title: str = "Untitled",
        footer: str | None = None,
        colour: int | None = None,
        entries: list[str] = [],
        fmt: str = "",
        prepend: str = "",
        append: str = "",
        length: int = 10,
        timeout: int = 30,
        return_index: bool = False,
    ):
        self.extras = extras
        self.entries = entries
        self.title = title
        self.footer = footer
        self.timeout = timeout
        self.return_index = return_index
        self.length = length
        self.colour = colour
        self.fmt = fmt
        self.prepend = prepend
        self.append = append
        self.pages = []

    def formatter(self, chunk):
        return "\n".join(
            f"{self.prepend}{self.fmt}{value}{self.fmt[::-1]}{self.append}"
            for value in chunk
        )

    async def paginate(self, ctx, location=None, user=None) -> None:
        if self.colour is None:
            self.colour = ctx.bot.config.game.primary_colour

        if self.extras:
            self.pages = [p for p in self.extras if isinstance(p, discord.Embed)]

        if self.entries:
            chunks = list(pager(self.entries, self.length))

            for index, chunk in enumerate(chunks):
                page = discord.Embed(
                    title=f"{self.title} - {index + 1}/{len(chunks)}", color=self.colour
                )
                page.description = self.formatter(chunk)

                if self.footer:
                    page.set_footer(text=self.footer)
                self.pages.append(page)

        view = NormalPaginator(ctx, self.pages, timeout=self.timeout)

        await view.start(location or ctx, user=user)


class ChooseLong(discord.ui.View):
    def __init__(
        self,
        ctx: Context,
        future: asyncio.Future,
        pages: list[discord.Embed],
        *args,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.ctx = ctx
        self.future = future
        self.current = 0
        self.pages = pages
        self.max = len(self.pages) - 1
        self.message: discord.Message | None = None
        self.allowed_user = ctx.author

    async def start(
        self,
        messagable: discord.abc.Messageable,
        user: discord.User | None = None,
    ) -> None:
        self.allowed_user = (
            user
            if user
            else (
                messagable
                if isinstance(messagable, (discord.User, discord.Member))
                else self.ctx.author
            )
        )
        self.message = await messagable.send(embed=self.pages[0], view=self)

    def cleanup(self) -> None:
        asyncio.create_task(self.message.delete())

    async def update(self, interaction: discord.Interaction | None = None) -> None:
        # Discord requires every component click to be acknowledged within 3s,
        # otherwise the client shows "<app> didn't respond in time". Editing the
        # message through the interaction response both updates it and acks the click.
        if interaction is not None and not interaction.response.is_done():
            await interaction.response.edit_message(embed=self.pages[self.current])
        else:
            await self.message.edit(embed=self.pages[self.current])

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if self.allowed_user.id == interaction.user.id:
            return True
        else:
            asyncio.create_task(
                interaction.response.send_message(
                    _("This command was not initiated by you."), ephemeral=True
                )
            )
            return False

    async def on_timeout(self) -> None:
        self.cleanup()
        self.future.set_exception(NoChoice("You didn't choose anything."))

    @discord.ui.button(label="First", style=discord.ButtonStyle.blurple, row=0)
    async def first(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.current = 0
        await self.update(interaction)

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.blurple, row=0)
    async def previous(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if self.current != 0:
            self.current -= 1
        await self.update(interaction)

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.red, row=0)
    async def stop_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not interaction.response.is_done():
            await interaction.response.defer()
        await self.on_timeout()
        self.stop()

    @discord.ui.button(label="Next", style=discord.ButtonStyle.blurple, row=0)
    async def next(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if self.current != self.max:
            self.current += 1
        await self.update(interaction)

    @discord.ui.button(label="Last", style=discord.ButtonStyle.blurple, row=0)
    async def last(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.current = self.max
        await self.update(interaction)

    async def handle(
        self, interaction: discord.Interaction, selected: str | int
    ) -> None:
        self.future.set_result(selected)
        self.stop()
        self.cleanup()


class PagedChooseLong(ChooseLong):
    """Choose view that pages select options when there are more than 25 choices."""

    def __init__(
        self, ctx, future, pages, choice_pages, placeholder="Choose",
        return_index=False, timeout=30,
    ):
        super().__init__(ctx, future, pages, timeout=timeout)
        self.choice_pages = choice_pages
        self.return_index = return_index
        self.select = ChooseSelect(
            placeholder=placeholder, return_index=return_index, row=1
        )
        self.add_item(self.select)
        self._set_options()

    def _set_options(self):
        self.select.options = []
        offset = sum(len(page) for page in self.choice_pages[:self.current])
        for index, choice in enumerate(self.choice_pages[self.current], start=offset):
            label = str(choice)[:100]
            value = str(index) if self.return_index else label
            self.select.add_option(label=label, value=value)

    async def update(self, interaction=None):
        self._set_options()
        if interaction is not None and not interaction.response.is_done():
            await interaction.response.edit_message(
                embed=self.pages[self.current], view=self
            )
        else:
            await self.message.edit(embed=self.pages[self.current], view=self)

class NormalPaginator(ChooseLong):
    def __init__(
        self,
        ctx: Context,
        pages: list[discord.Embed],
        *args,
        **kwargs,
    ) -> None:
        super(ChooseLong, self).__init__(*args, **kwargs)
        self.ctx = ctx
        self.current = 0
        self.pages = pages
        self.max = len(self.pages) - 1

    async def on_timeout(self) -> None:
        self.cleanup()

    async def handle(
        self, interaction: discord.Interaction, selected: str | int
    ) -> None:
        self.stop()
        self.cleanup()


class ChooseShop(NormalPaginator):
    def __init__(
        self,
        ids: list[int],
        *args,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.ids = ids

    @discord.ui.button(label="Buy", style=discord.ButtonStyle.green, row=1, emoji="💰")
    async def buy(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.defer()
        item_id = self.ids[self.current]
        command = self.ctx.bot.get_command("buy")
        if not await command.can_run(self.ctx):
            return await interaction.followup.send(
                _("You don't have a character anymore."), ephemeral=True
            )
        if not await self.ctx.invoke(command, itemid=item_id):
            return
        del self.pages[self.current]
        del self.ids[self.current]

        if len(self.pages) == 0:
            self.stop()
            self.cleanup()
            return

        if self.current == self.max:
            self.current -= 1

        self.max = len(self.pages) - 1
        self.pages = [
            page.set_footer(
                text=_("Item {num} of {total}").format(
                    num=idx + 1, total=len(self.pages)
                )
            )
            for idx, page in enumerate(self.pages)
        ]

        await self.update(interaction)


class ShopPaginator:
    def __init__(
        self,
        entries: list[tuple[discord.Embed, int]] = [],
    ):
        self.entries = entries

    async def paginate(self, ctx, location=None, user=None) -> None:
        embeds = [i[0] for i in self.entries]
        ids = [i[1] for i in self.entries]
        view = ChooseShop(ids, ctx, embeds, timeout=90)

        await view.start(location or ctx)


class ChoosePaginator:
    def __init__(
        self,
        placeholder: str | None = None,
        choices: list[str] | None = None,
        extras: list[discord.Embed] = [],
        title: str = "Untitled",
        footer: str | None = None,
        colour: int | None = None,
        entries: list[str] = [],
        fmt: str = "",
        prepend: str = "",
        append: str = "",
        length: int = 10,
        timeout: int = 30,
        return_index: bool = False,
    ):
        self.extras = extras
        self.entries = entries
        self.placeholder = placeholder or title
        self.title = title
        self.footer = footer
        self.choices = choices or entries
        self.timeout = timeout
        self.return_index = return_index
        self.length = length
        self.colour = colour
        self.fmt = fmt
        self.prepend = prepend
        self.append = append
        self.pages = []

        entry_count = len(self.entries) + len(self.extras)
        assert entry_count == len(self.choices)
        assert entry_count >= 2

    def formatter(self, chunk):
        return "\n".join(
            f"{self.prepend}{self.fmt}{value}{self.fmt[::-1]}{self.append}"
            for value in chunk
        )

    async def paginate(self, ctx, location=None, user=None) -> str:
        if self.colour is None:
            self.colour = ctx.bot.config.game.primary_colour

        if len(self.choices) > 25:
            choice_pages = [self.choices[i:i + 25] for i in range(0, len(self.choices), 25)]
            total_pages = len(choice_pages)
            if self.extras:
                self.pages = []
                for page_index, start in enumerate(range(0, len(self.extras), 25), start=1):
                    chunk = self.extras[start:start + 25]
                    page = discord.Embed(
                        title=f"{self.title} - {page_index}/{total_pages}",
                        description="\\n\\n".join(
                            f"**{item.title or 'Option'}**\\n{(item.description or '')[:80]}"
                            for item in chunk
                        ),
                        colour=self.colour,
                    )
                    self.pages.append(page)
            else:
                self.pages = []
                chunks = [self.entries[i:i + 25] for i in range(0, len(self.entries), 25)]
                for page_index, chunk in enumerate(chunks, start=1):
                    page = discord.Embed(
                        title=f"{self.title} - {page_index}/{total_pages}",
                        description=self.formatter(chunk),
                        colour=self.colour,
                    )
                    if self.footer:
                        page.set_footer(text=self.footer)
                    self.pages.append(page)
            view = PagedChooseLong(
                ctx, asyncio.Future(), self.pages, choice_pages,
                placeholder=self.placeholder, return_index=self.return_index,
                timeout=self.timeout,
            )
            await view.start(location or ctx, user=user)
            return await view.future

        if self.extras:
            self.pages = [p for p in self.extras if isinstance(p, discord.Embed)]
        if self.entries:
            chunks = list(pager(self.entries, self.length))
            for index, chunk in enumerate(chunks):
                page = discord.Embed(
                    title=f"{self.title} - {index + 1}/{len(chunks)}", color=self.colour
                )
                page.description = self.formatter(chunk)
                if self.footer:
                    page.set_footer(text=self.footer)
                self.pages.append(page)

        future = asyncio.Future()
        view = ChooseLong(ctx, future, self.pages, timeout=self.timeout)
        select = ChooseSelect(
            placeholder=self.placeholder,
            return_index=self.return_index,
            row=1,
        )
        for index, choice in enumerate(self.choices):
            if not self.return_index:
                select.add_option(label=choice[:100])
            else:
                select.add_option(label=choice[:100], value=f"{index}")
        view.add_item(select)
        await view.start(location or ctx, user=user)
        return await future


class ChooseView(discord.ui.View):
    def __init__(
        self, ctx: commands.Context, future: asyncio.Future, *args, **kwargs
    ) -> None:
        super().__init__(*args, **kwargs)
        self.ctx = ctx
        self.future = future
        self.allowed_user = ctx.author

    async def start(
        self,
        embed: discord.Embed,
        messagable: discord.abc.Messageable,
        user: discord.User | None,
    ) -> None:
        self.allowed_user = (
            user
            if user
            else messagable
            if isinstance(messagable, (discord.User, discord.Member))
            else self.ctx.author
        )
        self.message = await messagable.send(embed=embed, view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if self.allowed_user.id == interaction.user.id:
            return True
        else:
            asyncio.create_task(
                interaction.response.send_message(
                    _("This command was not initiated by you."), ephemeral=True
                )
            )
            return False

    async def on_timeout(self) -> None:
        self.future.set_exception(NoChoice("You didn't choose anything."))

    async def handle(
        self, interaction: discord.Interaction, selected: str | int
    ) -> None:
        self.future.set_result(selected)
        self.stop()
        await interaction.message.edit(view=discord.ui.View())


class ChooseSelect(discord.ui.Select):
    def __init__(self, return_index: bool = False, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.return_index = return_index

    async def callback(self, interaction: discord.Interaction) -> None:
        if not interaction.response.is_done():
            await interaction.response.defer()
        if self.return_index:
            await self._view.handle(interaction, int(self.values[0]))
        else:
            await self._view.handle(interaction, self.values[0])


class Choose:
    def __init__(
        self,
        entries: list[str],
        title: str = "Untitled",
        placeholder: str | None = None,
        choices: list[str] | None = None,
        footer: str | None = None,
        colour: int | None = None,
        timeout: int = 30,
        return_index: bool = False,
    ):
        self.entries = entries
        self.placeholder = placeholder or title
        self.choices = choices if choices is not None else entries
        self.title = title
        self.footer = footer
        self.colour = colour
        self.timeout = timeout
        self.return_index = return_index

        assert len(self.entries) == len(self.choices)
        assert 2 <= len(self.entries) <= 25

    async def paginate(self, ctx, location=None, user=None) -> str:
        if self.colour is None:
            self.colour = ctx.bot.config.game.primary_colour

        future = asyncio.Future()
        view = ChooseView(ctx, future, timeout=self.timeout)
        select = ChooseSelect(
            placeholder=self.placeholder, return_index=self.return_index
        )
        em = discord.Embed(title=self.title, description="", colour=self.colour)
        for index, chunk in enumerate(self.entries):
            em.description = f"{em.description}\U0001f539 {chunk}\n"
            if not self.return_index:
                select.add_option(label=self.choices[index])
            else:
                select.add_option(label=self.choices[index], value=f"{index}")

        if self.footer:
            em.set_footer(text=self.footer)

        view.add_item(select)

        await view.start(em, location or ctx, user=user)

        return await future
