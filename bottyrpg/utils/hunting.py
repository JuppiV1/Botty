"""Hunting encounter tables and scalable rarity calculations."""
from __future__ import annotations

import random

RARITIES = ("Normal", "Rare", "Epic", "Elite", "Super", "Legendary", "God")
# Player-provided starting distribution at character level 1 (luck 1.0).
LEVEL_ONE = (40, 30, 15, 5, 3, 2, 5)
# A smooth progression target at level 30; values sum to 100.
LEVEL_THIRTY = (10, 25, 20, 12, 10, 10, 13)

MONSTERS = {
    "Normal": [
        {"name": "Wild Boar", "hp": 35, "attack": 8, "defense": 3, "drop": ("Boar Hide", 18)},
        {"name": "Forest Wolf", "hp": 42, "attack": 10, "defense": 4, "drop": ("Wolf Fang", 22)},
        {"name": "Giant Spider", "hp": 38, "attack": 9, "defense": 3, "drop": ("Spider Silk", 20)},
    ],
    "Rare": [
        {"name": "Dire Wolf", "hp": 85, "attack": 18, "defense": 8, "drop": ("Dire Fang", 55)},
        {"name": "Ironhide Stag", "hp": 95, "attack": 16, "defense": 12, "drop": ("Ironhide Antler", 60)},
        {"name": "Cave Stalker", "hp": 90, "attack": 20, "defense": 7, "drop": ("Stalker Claw", 58)},
    ],
    "Epic": [
        {"name": "Frost Troll", "hp": 170, "attack": 32, "defense": 18, "drop": ("Frost Core", 130)},
        {"name": "Marsh Hydra", "hp": 190, "attack": 30, "defense": 22, "drop": ("Hydra Scale", 145)},
        {"name": "Ashen Wyvern", "hp": 180, "attack": 36, "defense": 16, "drop": ("Wyvern Talon", 150)},
    ],
    "Elite": [
        {"name": "Ancient Treant", "hp": 260, "attack": 42, "defense": 25, "drop": ("Ancient Bark", 260)},
        {"name": "Thunder Behemoth", "hp": 300, "attack": 48, "defense": 24, "drop": ("Storm Core", 290)},
    ],
    "Super": [
        {"name": "Abyssal Devourer", "hp": 420, "attack": 62, "defense": 34, "drop": ("Abyssal Fang", 500)},
        {"name": "Infernal Colossus", "hp": 460, "attack": 66, "defense": 38, "drop": ("Infernal Shard", 550)},
    ],
    "Legendary": [
        {"name": "Worldbreaker Dragon", "hp": 650, "attack": 85, "defense": 48, "drop": ("Dragon Heart", 950)},
        {"name": "Eternal Lich", "hp": 610, "attack": 92, "defense": 42, "drop": ("Eternal Phylactery", 1000)},
    ],
}

REWARD_RANGES = {
    "Normal": ((40, 90), (20, 45)),
    "Rare": ((90, 180), (45, 90)),
    "Epic": ((180, 350), (90, 170)),
    "Elite": ((350, 700), (170, 320)),
    "Super": ((700, 1300), (320, 600)),
    "Legendary": ((1300, 2500), (600, 1100)),
    "God": ((2500, 5000), (1100, 2200)),
}


def rarity_weights(level: int, luck: float, has_god_monsters: bool) -> dict[str, float]:
    """Interpolate by character level, then apply luck as a rarity-weight multiplier."""
    level = max(1, min(30, int(level)))
    luck = max(0.1, min(3.0, float(luck)))
    progress = (level - 1) / 29
    weights = []
    for index, (start, end) in enumerate(zip(LEVEL_ONE, LEVEL_THIRTY)):
        value = start + (end - start) * progress
        if index == len(RARITIES) - 1 and not has_god_monsters:
            value = 0.0
        # Higher luck progressively favours rarer tiers; level remains an independent input.
        value *= luck ** (index * 0.10)
        weights.append(value)
    total = sum(weights)
    if total <= 0:
        return {"Normal": 100.0}
    return {rarity: weight * 100 / total for rarity, weight in zip(RARITIES, weights)}


def roll_rarity(level: int, luck: float, has_god_monsters: bool) -> str:
    weights = rarity_weights(level, luck, has_god_monsters)
    return random.choices(list(weights), weights=list(weights.values()), k=1)[0]


def roll_god_monster(monsters: list[dict], follower_god: str | None) -> dict:
    """Each active God starts equally weighted; a player's own God gets 3x weight."""
    weights = [3 if follower_god and m["god"].casefold() == follower_god.casefold() else 1 for m in monsters]
    return random.choices(monsters, weights=weights, k=1)[0]
