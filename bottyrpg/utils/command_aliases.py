"""Resolve spaced prefix-command names to existing compact BottyRPG commands."""
from __future__ import annotations

import re


def rewrite_spaced_command(content: str, prefix: str, command_names) -> str:
    """Rewrite the longest registered command match and preserve its raw arguments."""
    if not prefix or content[: len(prefix)].casefold() != prefix.casefold():
        return content

    body = content[len(prefix):]
    words = list(re.finditer(r"\S+", body))
    if not words:
        return content

    available = {str(name).casefold(): str(name) for name in command_names}
    for end in range(len(words), 0, -1):
        registered = available.get("".join(word[0] for word in words[:end]).casefold())
        if registered is not None:
            return f"{prefix}{registered}{body[words[end - 1].end():]}"
    return content


async def is_command_message(bot, message) -> bool:
    """Return whether the message resolves to a registered prefix command."""
    return (await bot.get_context(message)).valid
