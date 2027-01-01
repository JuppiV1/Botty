"""Custom god raid spawns.

Game masters add god raid spawns with ``%gm godspawn add``; they are saved to ``godspawns.json`` next to
``config.toml`` and run through the generic ``%godspawn <name> <hp>`` command.
"""
import json
import logging

from bottyrpg.paths import ROOT

log = logging.getLogger("bottyrpg.godspawns")

SPAWNS_PATH = ROOT / "godspawns.json"
MAX_SPAWNS = 25

def load_spawns() -> list:
    """Custom spawns: [{name, god, boss, min_dmg, max_dmg}, ...]."""
    try:
        data = json.loads(SPAWNS_PATH.read_text(encoding="utf-8"))
        return [
            {
                "name": str(s["name"]).lower(),
                "god": str(s["god"]),
                "boss": str(s["boss"]),
                "min_dmg": int(s["min_dmg"]),
                "max_dmg": int(s["max_dmg"]),
            }
            for s in data
        ]
    except FileNotFoundError:
        return []
    except Exception as e:
        log.warning("could not read godspawns.json (%s); ignoring it", e)
        return []


def save_spawns(spawns: list) -> None:
    SPAWNS_PATH.write_text(json.dumps(spawns, indent=2, ensure_ascii=False), encoding="utf-8")
