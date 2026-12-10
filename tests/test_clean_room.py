"""Ensure the installable application contains only independently authored modules."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "bottyrpg"

EXPECTED_FILES = {
    "__init__.py",
    "__main__.py",
    "core/__init__.py",
    "core/bot.py",
    "core/config.py",
    "core/logging.py",
    "core/services.py",
    "db/__init__.py",
    "db/migrations.py",
    "cogs/__init__.py",
    "cogs/admin.py",
    "cogs/general.py",
}


class CleanRoomTests(unittest.TestCase):
    def test_application_package_contains_only_new_modules(self):
        actual = {
            path.relative_to(PACKAGE).as_posix()
            for path in PACKAGE.rglob("*")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
        }
        self.assertEqual(actual, EXPECTED_FILES)

    def test_application_has_no_legacy_source_markers(self):
        forbidden = ("idlerpg", "gelbpunkt", "diniboy")
        for path in PACKAGE.rglob("*.py"):
            source = path.read_text(encoding="utf-8").casefold()
            for marker in forbidden:
                self.assertNotIn(marker, source, f"{marker} found in {path}")


if __name__ == "__main__":
    unittest.main()
