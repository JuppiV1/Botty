"""PostgreSQL integration tests for personal quest persistence and rewards."""
import asyncio
import os
import uuid

import pytest

asyncpg = pytest.importorskip("asyncpg")


def test_quest_schema_progress_limit_and_one_time_reward_on_postgres():
    dsn = os.getenv("BOTTY_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("BOTTY_TEST_DATABASE_URL is not configured")

    from bottyrpg.cogs.quests import Quests

    async def scenario():
        schema = f"quest_test_{uuid.uuid4().hex}"
        admin = await asyncpg.connect(dsn)
        pool = None
        try:
            await admin.execute(f'CREATE SCHEMA "{schema}"')
            pool = await asyncpg.create_pool(dsn, server_settings={"search_path": schema})
            async with pool.acquire() as conn:
                await conn.execute("""
                    CREATE TABLE profile (
                        "user" BIGINT PRIMARY KEY,
                        money BIGINT NOT NULL DEFAULT 0,
                        xp BIGINT NOT NULL DEFAULT 0
                    );
                    INSERT INTO profile ("user") VALUES (7001);
                """)

            cog = Quests(type("BotStub", (), {"pool": pool})())
            await cog.cog_load()

            async with pool.acquire() as conn:
                tables = await conn.fetch(
                    "SELECT tablename FROM pg_tables WHERE schemaname=$1", schema
                )
                assert {"botty_player_quests", "botty_player_quest_draws"} <= {
                    row["tablename"] for row in tables
                }
                await conn.execute("""
                    INSERT INTO botty_player_quest_draws (user_id, last_draw_at)
                    VALUES (7001, NOW());
                    INSERT INTO botty_player_quests
                        (user_id, rank, title, min_level, min_difficulty,
                         target_count, reward_gold, reward_xp)
                    VALUES
                        (7001, 'F', 'First', 1, 1, 2, 125, 900),
                        (7001, 'E', 'Second', 2, 2, 1, 250, 1800);
                """)
                assert await Quests._has_quest_capacity(conn, 7001) is False
                await conn.execute(
                    "UPDATE botty_player_quests SET status='abandoned' "
                    "WHERE user_id=7001 AND title='Second'"
                )
                assert await conn.fetchval(
                    "SELECT last_draw_at FROM botty_player_quest_draws WHERE user_id=7001"
                ) is not None

            assert await cog.record_adventure(7001, 1) == []
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT progress, status FROM botty_player_quests "
                    "WHERE user_id=7001 AND title='First'"
                )
                assert (row["progress"], row["status"]) == (1, "active")

            assert await cog.record_adventure(7001, 1) == [(1, 125, 900)]
            assert await cog.record_adventure(7001, 1) == []
            async with pool.acquire() as conn:
                profile = await conn.fetchrow('SELECT money, xp FROM profile WHERE "user"=7001')
                quest = await conn.fetchrow(
                    "SELECT progress, status FROM botty_player_quests "
                    "WHERE user_id=7001 AND title='First'"
                )
                assert (profile["money"], profile["xp"]) == (125, 900)
                assert (quest["progress"], quest["status"]) == (2, "completed")
        finally:
            if pool is not None:
                await pool.close()
            await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            await admin.close()

    asyncio.run(scenario())
