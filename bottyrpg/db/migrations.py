"""Ordered, transactional, repeat-safe SQL migration runner."""

from __future__ import annotations

import logging
from pathlib import Path

import asyncpg

from bottyrpg.core.config import Settings

log = logging.getLogger(__name__)
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


async def apply_migrations(settings: Settings) -> list[str]:
    connection = await asyncpg.connect(dsn=settings.postgres_dsn)
    applied_now: list[str] = []
    try:
        async with connection.transaction():
            await connection.execute(
                """CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )"""
            )
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            async with connection.transaction():
                already_applied = await connection.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM schema_migrations WHERE version = $1)",
                    path.name,
                )
                if already_applied:
                    continue
                sql = path.read_text(encoding="utf-8")
                await connection.execute(sql)
                await connection.execute(
                    "INSERT INTO schema_migrations(version) VALUES($1)", path.name
                )
                applied_now.append(path.name)
                log.info("Applied database migration %s", path.name)
    finally:
        await connection.close()
    return applied_now
