"""Resolve spaced prefix-command names to existing compact BottyRPG commands.

For example, ``b trial spawn`` resolves to the registered ``trialspawn`` command.
The resolver only changes command-name parsing; arguments and command callbacks are
left untouched.
"""
from __future__ import annotations


def rewrite_spaced_command(content: str, prefix: str, command_names) -> str:
    """Rewrite the longest spaced command-name match after a literal prefix.

    ``command_names`` should be the keys from ``Bot.all_commands`` (which includes
    registered aliases). Unknown commands and normal chat are returned unchanged.
    """
    if not prefix or not content[: len(prefix)].casefold() == prefix.casefold():
        return content

    body = content[len(prefix):]
    tokens = body.strip().split()
    if not tokens:
        return content

    available = {str(name).casefold(): str(name) for name in command_names}
    for end in range(len(tokens), 0, -1):
        candidate = "".join(tokens[:end]).casefold()
        registered = available.get(candidate)
        if registered is not None:
            remainder = " ".join(tokens[end:])
            rewritten = f"{prefix}{registered}"
            if remainder:
                rewritten += f" {remainder}"
            return rewritten

    return content
