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

    # Every command gets its shortest available unique prefix, including one character.
    # Explicit aliases always win, and ambiguous prefixes are never guessed.
    names = tuple(canonical)
    for name in names:
        for size in range(1, len(name) + 1):
            short = name[:size]
            if short in available:
                continue
            if sum(other.startswith(short) for other in names) == 1:
                available[short] = canonical[name]
                break
    return available


def command_name_map(bot):
    """Map compact root and nested command paths to discord.py's spaced qualified names."""
    mapping = dict(bot.all_commands)

    def path_variants(command):
        names = [command.name, *getattr(command, "aliases", ())]
        parent = getattr(command, "parent", None)
        if parent is None:
            return names
        return [
            f"{parent_path} {name}"
            for parent_path in path_variants(parent)
            for name in names
        ]

    for command in bot.walk_commands():
        qualified = command.qualified_name
        for path in path_variants(command):
            key = "".join(path.split()).casefold()
            # Never let a compact nested alias overwrite a real root command or alias.
            if key not in mapping:
                mapping[key] = qualified
    return mapping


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
    """Give every command a collision-free short alias at every command level."""
    children = sorted(
        getattr(container, "commands", ()),
        key=lambda command: command.name.casefold(),
    )
    registry = container.all_commands
    names = {command.name.casefold() for command in children}

    def add_alias(command, alias):
        alias = alias.casefold()
        if not alias or alias == command.name.casefold():
            return False
        existing = registry.get(alias)
        if existing is not None and existing is not command:
            return False
        if existing is None:
            registry[alias] = command
        if alias not in command.aliases:
            command.aliases.append(alias)
        return True

    # Honour the explicit requested shorthand for hunt before generating other aliases.
    for command in children:
        if command.name.casefold() == "hunt":
            add_alias(command, "h")

    for command in children:
        name = command.name.casefold()
        added = False
        callback_name = getattr(getattr(command, "callback", None), "__name__", "")
        words = [part for part in callback_name.casefold().split("_") if part]
        candidates = []
        if len(words) > 1:
            candidates.append("".join(word[0] for word in words))

        # Shortest unique prefix, including a single letter where it is unambiguous.
        for size in range(1, len(name)):
            short = name[:size]
            if sum(other.startswith(short) for other in names) == 1:
                candidates.append(short)
                break

        # A pronounceable consonant abbreviation is useful when names share prefixes.
        consonants = "".join(char for char in name if char not in "aeiou")
        for size in range(1, len(consonants) + 1):
            candidates.append(consonants[:size])
        if len(name) > 2:
            candidates.extend((name[0] + name[-1], name[:2]))

        for candidate in candidates:
            if 1 <= len(candidate) < len(name) and add_alias(command, candidate):
                added = True
                break

        # Guarantee an alias shorter than the command, even for colliding names.
        alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
        if not added and len(name) == 2:
            for candidate in alphabet:
                if add_alias(command, candidate):
                    added = True
                    break
        elif not added and len(name) > 2:
            for candidate in alphabet:
                if add_alias(command, candidate):
                    added = True
                    break
            if not added:
                for first in alphabet:
                    for second in alphabet:
                        if add_alias(command, first + second):
                            added = True
                            break
                    if added:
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
