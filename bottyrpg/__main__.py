"""Command-line entry point for BottyRPG."""

from __future__ import annotations

import argparse
import asyncio

from dotenv import load_dotenv

from bottyrpg.core.config import Settings
from bottyrpg.db.migrations import apply_migrations


def main() -> None:
    parser = argparse.ArgumentParser(prog="bottyrpg")
    parser.add_argument("command", nargs="?", choices=("run", "migrate"), default="run")
    args = parser.parse_args()
    load_dotenv()
    settings = Settings.from_env(require_discord_token=args.command != "migrate")

    if args.command == "migrate":
        applied = asyncio.run(apply_migrations(settings))
        if applied:
            print("Applied database migrations:")
            for migration in applied:
                print(f"  - {migration}")
        else:
            print("Database schema is already up to date.")
        return

    from bottyrpg.core.logging import configure_logging
    from bottyrpg.core.bot import create_bot

    configure_logging(settings.log_level)
    bot = create_bot(settings)
    bot.run(settings.discord_bot_token, log_handler=None)


if __name__ == "__main__":
    main()
