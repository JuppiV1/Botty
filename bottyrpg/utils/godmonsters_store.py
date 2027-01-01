"""Persistent, dynamic God Monster definitions, keyed by God name."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from bottyrpg.paths import ROOT

log = logging.getLogger("bottyrpg.godmonsters")
GOD_MONSTERS_PATH = ROOT / "godmonsters.json"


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
            rewards = [
                {
                    "name": _clean_quoted_text(r["name"], 100),
                    "value": max(1, int(r["value"])),
                    "chance": max(0.0, min(100.0, float(r.get("chance", 100)))),
                }
                for r in item.get("rewards", [])
                if r.get("name")
            ]
            monsters.append({
                "god": _clean_quoted_text(item["god"], 50),
                "name": _clean_quoted_text(item["name"], 80),
                "description": _clean_quoted_text(item.get("description", ""), 500),
                "hp": max(1, int(item["hp"])),
                "attack": max(1, int(item["attack"])),
                "defense": max(0, int(item["defense"])),
                "enabled": bool(item.get("enabled", False)),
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
    return [
        m for m in monsters
        if m["enabled"] and m["rewards"] and m["god"].casefold() in registered
    ]
