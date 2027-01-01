"""Filesystem locations for the bundled BottyRPG package (independent of the working directory)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS_DIR = ROOT / "assets"
LOCALE_DIR = ROOT / "locales"
CONFIG_PATH = ROOT / "config.toml"
