"""Resolve readable and short prefix-command names to registered commands."""
from __future__ import annotations

import re


def _command_names(command_names):
    """Build exact aliases plus collision-free short prefixes for registered commands."""
    available = {}
    canonical = {}

    if hasattr(command_names, "items"):
        for key, command in command_names.items():
            name = str(command) if isinstance(command, str) else str(getattr(command, "name", key))
            available[str(key).casefold()] = name
            canonical[name.casefold()] = name
    else:
        for item in command_names:
            name = str(item)
            available[name.casefold()] = name
            canonical[name.casefold()] = name

    # Every command gets its shortest unique prefix (minimum two characters).
    # Explicit aliases always win, and ambiguous prefixes are never guessed.
    names = tuple(canonical)
    for name in names:
        for size in range(2, len(name) + 1):
            short = name[:size]
            if short in available:
                continue
            if sum(other.startswith(short) for other in names) == 1:
                available[short] = canonical[name]
                break
    return available


def rewrite_spaced_command(content: str, prefix: str, command_names) -> str:
    """Rewrite the longest registered command match and preserve raw arguments."""
    if not prefix or content[: len(prefix)].casefold() != prefix.casefold():
        return content

    body = content[len(prefix):]
    words = list(re.finditer(r"\S+", body))
    if not words:
        return content

    available = _command_names(command_names)
    for end in range(len(words), 0, -1):
        registered = available.get("".join(word[0] for word in words[:end]).casefold())
        if registered is not None:
            return f"{prefix}{registered}{body[words[end - 1].end():]}"
    return content


async def is_command_message(bot, message) -> bool:
    """Return whether the message resolves to a registered prefix command."""
    return (await bot.get_context(message)).valid



def register_short_aliases(container) -> None:
    """Register each command's shortest collision-free prefix at every command level."""
    children = list(getattr(container, "commands", ()))
    registry = container.all_commands
    names = {command.name.casefold() for command in children}

    for command in children:
        name = command.name.casefold()
        for size in range(2, len(name) + 1):
            short = name[:size]
            if sum(other.startswith(short) for other in names) != 1:
                continue
            if short == name:
                break
            existing = registry.get(short)
            if existing is not None and existing is not command:
                continue
            if existing is None:
                registry[short] = command
            if short not in command.aliases:
                command.aliases.append(short)
            break

    for command in children:
        if hasattr(command, "commands") and hasattr(command, "all_commands"):
            register_short_aliases(command)



async def process_commands_and_check(bot, message) -> bool:
    """Run prefix commands and report whether the message resolved to a command.

    Call this before AI chat handling so valid (including spaced) commands never reach AI.
    """
    await bot.process_commands(message)
    return await is_command_message(bot, message)
