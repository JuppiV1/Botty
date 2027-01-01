"""Resolve spaced prefix-command names to existing compact BottyRPG commands.

For example, ``b trial spawn`` resolves to the registered ``trialspawn`` command.
The resolver only changes command-name parsing; arguments and command callbacks are
left untouched.
"""
from __future__ import annotations

import re


def rewrite_spaced_command(content: str, prefix: str, command_names) -> str:
    """Rewrite the longest spaced command-name match after a literal prefix.

    ``command_names`` should be the keys from ``Bot.all_commands`` (which includes
    registered aliases). Unknown commands and normal chat are returned unchanged.
    """
    if not prefix or not content[: len(prefix)].casefold() == prefix.casefold():
        return content


async def is_command_message(bot, message) -> bool:
    """Return whether the message resolves to a registered prefix command."""
    return (await bot.get_context(message)).valid

    body = content[len(prefix):]
    words = list(re.finditer(r"\\S+", body))
    if not words:
        return content

    available = {str(name).casefold(): str(name) for name in command_names}
    for end in range(len(words), 0, -1):
        registered = available.get("".join(word[0] for word in words[:end]).casefold())
        if registered is not None:
            return f"{prefix}{registered}{body[words[end - 1].end():]}"
    return content
