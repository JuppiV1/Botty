"""Lifecycle-managed connections to external infrastructure."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import asyncpg
from redis.asyncio import Redis

from bottyrpg.core.config import Settings

log = logging.getLogger(__name__)


@dataclass(slots=True)
class Services:
    postgres: asyncpg.Pool
    redis: Redis

    @classmethod
    async def connect(cls, settings: Settings) -> "Services":
        postgres = await asyncpg.create_pool(
            dsn=settings.postgres_dsn,
            min_size=1,
            max_size=10,
            command_timeout=30,
        )
        redis: Redis | None = None
        try:
            await postgres.fetchval("SELECT 1")
            redis = Redis.from_url(settings.redis_url, decode_responses=True)
            await redis.ping()
        except Exception:
            await postgres.close()
            if redis is not None:
                await redis.aclose()
            raise
        log.info("Connected to PostgreSQL and Redis")
        return cls(postgres=postgres, redis=redis)

    async def close(self) -> None:
        await self.redis.aclose()
        await self.postgres.close()
        log.info("Infrastructure connections closed")
