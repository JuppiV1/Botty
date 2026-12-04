"""Tiny built-in replacement for the unpublished ``fantasy_names`` package (random weapon names)."""
import random

_PREFIX = ["Ancient", "Blazing", "Cursed", "Dread", "Ember", "Frost", "Gilded", "Hallowed",
           "Iron", "Jade", "Kingsbane", "Lunar", "Mournful", "Night", "Obsidian", "Phantom",
           "Quicksilver", "Runed", "Storm", "Thorn", "Umbral", "Vengeful", "Wyrm", "Zealot's"]
_SUFFIX = ["of Ash", "of the Abyss", "of Dawn", "of Echoes", "of Fury", "of the Fallen",
           "of Glory", "of the Void", "of Whispers", "of Dusk", "of the Phoenix", "of Ruin"]


def weapon_name(type_: str) -> str:
    name = f"{random.choice(_PREFIX)} {type_}"
    return f"{name} {random.choice(_SUFFIX)}" if random.random() < 0.6 else name
