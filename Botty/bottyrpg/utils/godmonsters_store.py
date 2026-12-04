"""Persistent, dynamic God Monster definitions, keyed by God name."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from bottyrpg.paths import ROOT

log = logging.getLogger("bottyrpg.godmonsters")
GOD_MONSTERS_PATH = ROOT / "godmonsters.json"
MAX_MONSTER_HP = 1_000_000
MAX_MONSTER_ATTACK = 100_000
MAX_MONSTER_DEFENSE = 100_000
MAX_REWARD_VALUE = 5_000_000
MAX_REWARD_TYPES = 50


def _clean_quoted_text(value: object, limit: int) -> str:
    text = str(value)[:limit].strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"\"", "'"}:
        text = text[1:-1].strip()
    return text


def load_god_monsters() -> list[dict]:
    try:
        raw = json.loads(GOD_MONSTERS_PATH.read_text(encoding="utf-8"))
        monsters = []
        for item in raw:
            rewards = []
            for reward in item.get("rewards", [])[:MAX_REWARD_TYPES]:
                if not reward.get("name"):
                    continue
                try:
                    value = int(reward["value"])
                    chance = float(reward.get("chance", 100))
                except (KeyError, TypeError, ValueError):
                    continue
                rewards.append({
                    "name": _clean_quoted_text(reward["name"], 100),
                    "value": max(1, min(MAX_REWARD_VALUE, value)),
                    "chance": max(0.0, min(100.0, chance)),
                })
            monsters.append({
                "god": _clean_quoted_text(item["god"], 50),
                "name": _clean_quoted_text(item["name"], 80),
                "description": _clean_quoted_text(item.get("description", ""), 500),
                "hp": max(1_000, min(MAX_MONSTER_HP, int(item["hp"]))),
                "attack": max(50, min(MAX_MONSTER_ATTACK, int(item["attack"]))),
                "defense": max(10, min(MAX_MONSTER_DEFENSE, int(item["defense"]))),
                "enabled": bool(item.get("enabled", False)) and bool(rewards),
                "rewards": rewards,
            })
        return monsters
    except FileNotFoundError:
        return []
    except Exception:
        log.exception("Could not read %s; God Monsters are temporarily unavailable", GOD_MONSTERS_PATH)
        return []


def save_god_monsters(monsters: list[dict]) -> None:
    GOD_MONSTERS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp = GOD_MONSTERS_PATH.with_suffix(".json.tmp")
    temp.write_text(json.dumps(monsters, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, GOD_MONSTERS_PATH)


def active_god_monsters(monsters: list[dict], gods: list[dict]) -> list[dict]:
    """Only enabled monsters with at least one configured reward and a live God qualify."""
    registered = {g["name"].casefold() for g in gods}
    active = []
    seen_gods = set()
    for monster in monsters:
        god_key = monster["god"].casefold()
        if (
            monster["enabled"]
            and monster["rewards"]
            and god_key in registered
            and god_key not in seen_gods
        ):
            active.append(monster)
            seen_gods.add(god_key)
    return active
