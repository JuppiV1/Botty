"""Persistent god list.

``config.toml`` provides the starting gods. As soon as a game master edits the gods with
``%gm god ...`` the full list is written to ``gods.json`` next to ``config.toml``; from then on
that file is the source of truth (delete it to go back to the gods in ``config.toml``).
"""
import json
import logging

from bottyrpg.paths import ROOT

log = logging.getLogger("bottyrpg.gods")

GODS_PATH = ROOT / "gods.json"
MIN_GODS = 2  # the god picker needs at least 2 options


def load_gods(default: list) -> list:
    """Gods from ``gods.json`` if it exists and is valid, else ``default`` (config.toml)."""
    try:
        data = json.loads(GODS_PATH.read_text(encoding="utf-8"))
        gods = [
            {
                "name": str(g["name"]),
                "user": int(g["user"]),
                "description": str(g.get("description", "")),
                "boundary_low": float(g["boundary_low"]),
                "boundary_high": float(g["boundary_high"]),
            }
            for g in data
        ]
        if MIN_GODS <= len(gods):
            return gods
        log.warning("gods.json has %s gods (need at least %s); ignoring it", len(gods), MIN_GODS)
    except FileNotFoundError:
        pass
    except Exception as e:
        log.warning("could not read gods.json (%s); using config.toml gods", e)
    return list(default)


def save_gods(gods: list) -> None:
    GODS_PATH.write_text(json.dumps(gods, indent=2, ensure_ascii=False), encoding="utf-8")
