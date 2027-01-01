"""Validate required environment variables without printing their values."""

from __future__ import annotations

from dotenv import load_dotenv

from bottyrpg.core.config import ConfigurationError, Settings


def main() -> int:
    load_dotenv()
    try:
        settings = Settings.from_env()
    except ConfigurationError as exc:
        print(f"Configuration problem: {exc}")
        return 1
    print("Configuration looks valid.")
    print(f"Configured owner IDs: {len(settings.owner_ids)}")
    print(f"PostgreSQL target: {settings.postgres_host}:{settings.postgres_port}/{settings.postgres_db}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
