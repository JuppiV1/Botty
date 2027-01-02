"""PostgreSQL integration test for community raid persistence."""
import asyncio
import os
import uuid

import pytest

asyncpg = pytest.importorskip("asyncpg")


def test_community_raid_tables_and_medal_balance_on_postgres():
    dsn = os.getenv("BOTTY_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("BOTTY_TEST_DATABASE_URL is not configured")

    from bottyrpg.cogs.community_raid import CommunityRaids

    async def scenario():
        schema = f"raid_test_{uuid.uuid4().hex}"
        admin = await asyncpg.connect(dsn)
        pool = None
        try:
            await admin.execute(f'CREATE SCHEMA "{schema}"')
            pool = await asyncpg.create_pool(dsn, server_settings={"search_path": schema})
            cog = CommunityRaids(type("BotStub", (), {"pool": pool})())
            await cog.cog_load()
            async with pool.acquire() as conn:
                tables = await conn.fetch(
                    "SELECT tablename FROM pg_tables WHERE schemaname=$1", schema
                )
                assert {
                    "botty_raid_medals",
                    "botty_raid_history",
                    "botty_raid_participants",
                    "botty_trials",
                    "botty_trial_participants",
                    "botty_trial_stamina",
                    "botty_trial_kicked_participants",
                    "botty_trial_spawn_cooldowns",
                } <= {row["tablename"] for row in tables}
                status_column = await conn.fetchval(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_schema=$1 AND table_name='botty_raid_history' AND column_name='status'",
                    schema,
                )
                assert status_column == 1
                trial_columns = await conn.fetch(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema=$1 AND table_name='botty_trials'",
                    schema,
                )
                assert {"started_at", "expires_at", "auto_public_done"} <= {
                    row["column_name"] for row in trial_columns
                }
                await conn.execute(
                    "INSERT INTO botty_trials "
                    "(code, guild_id, channel_id, creator_id, boss_name, boss_level, max_hp, current_hp) "
                    "VALUES ('KICKTEST', 1, 1, 9000, 'Test Boss', 1, 100, 100)"
                )
                await conn.execute(
                    "INSERT INTO botty_trial_participants (trial_code, user_id) VALUES ('KICKTEST', 9001)"
                )
                await conn.execute(
                    "INSERT INTO botty_trials "
                    "(code, guild_id, channel_id, creator_id, boss_name, boss_level, max_hp, current_hp) "
                    "VALUES ('LATEST', 1, 1, 9000, 'Latest Boss', 2, 200, 200)"
                )
                await conn.execute(
                    "INSERT INTO botty_trial_participants (trial_code, user_id) "
                    "VALUES ('KICKTEST', 9000), ('LATEST', 9000)"
                )
                await conn.execute(
                    "UPDATE botty_trial_participants SET joined_at=NOW() - INTERVAL '1 hour' "
                    "WHERE trial_code='KICKTEST' AND user_id=9000"
                )
                assert (await cog._latest_joined_trial(9000))["code"] == "LATEST"
                assert (await cog._latest_owned_trial(9000))["code"] == "LATEST"
                await conn.execute(
                    "DELETE FROM botty_trial_participants WHERE trial_code='KICKTEST' AND user_id=9001"
                )
                await conn.execute(
                    "INSERT INTO botty_trial_kicked_participants (trial_code, user_id) "
                    "VALUES ('KICKTEST', 9001)"
                )
                assert await conn.fetchval(
                    "SELECT 1 FROM botty_trial_kicked_participants "
                    "WHERE trial_code='KICKTEST' AND user_id=9001"
                ) == 1
                # Simultaneous first attacks must create one stamina row,
                # then serialize their decrements under SELECT FOR UPDATE.
                async def spend_stamina():
                    async with pool.acquire() as attack_conn:
                        async with attack_conn.transaction():
                            await attack_conn.execute(
                                "INSERT INTO botty_trial_stamina (user_id, stamina) VALUES (8001, 5) "
                                "ON CONFLICT (user_id) DO NOTHING"
                            )
                            row = await attack_conn.fetchrow(
                                "SELECT stamina FROM botty_trial_stamina WHERE user_id=8001 FOR UPDATE"
                            )
                            await asyncio.sleep(0.01)
                            await attack_conn.execute(
                                "UPDATE botty_trial_stamina SET stamina=$1 WHERE user_id=8001",
                                row["stamina"] - 1,
                            )

                await asyncio.gather(spend_stamina(), spend_stamina())
                assert await conn.fetchval(
                    "SELECT stamina FROM botty_trial_stamina WHERE user_id=8001"
                ) == 3
                await conn.execute(
                    "INSERT INTO botty_raid_medals (user_id, medals) VALUES (7001, 12)"
                )
                await conn.execute(
                    "INSERT INTO botty_raid_medals (user_id, medals) VALUES (7001, 5) "
                    "ON CONFLICT (user_id) DO UPDATE SET medals = "
                    "botty_raid_medals.medals + EXCLUDED.medals"
                )
                assert await conn.fetchval(
                    "SELECT medals FROM botty_raid_medals WHERE user_id=7001"
                ) == 17
        finally:
            if pool is not None:
                await pool.close()
            await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            await admin.close()

    asyncio.run(scenario())
