"""Regression tests for adventure duration and quest XP level-ups."""
import asyncio
from types import SimpleNamespace

from bottyrpg.cogs.adventure import (
    adventure_duration,
    process_quest_levelup,
)


def test_adventure_duration_scales_more_gently_at_high_difficulty():
    assert adventure_duration(1).total_seconds() == 60 * 60
    assert adventure_duration(10).total_seconds() == 5.5 * 60 * 60
    assert adventure_duration(30).total_seconds() == 15.5 * 60 * 60
    assert adventure_duration(30) < __import__("datetime").timedelta(hours=30)


def test_quest_xp_triggers_levelup_rewards(monkeypatch):
    from bottyrpg.cogs.adventure import rpgtools

    monkeypatch.setattr(rpgtools, "xptolevel", lambda xp: 8)
    calls = []

    class Pool:
        async def fetchval(self, query, user_id):
            assert 'FROM profile' in query
            assert user_id == 42
            return 123456

    class Bot:
        pool = Pool()

        async def process_levelup(self, ctx, new_level, old_level):
            calls.append((ctx.author.id, new_level, old_level))

    ctx = SimpleNamespace(author=SimpleNamespace(id=42))
    level = asyncio.run(process_quest_levelup(Bot(), ctx, old_level=6))

    assert level == 8
    assert calls == [(42, 8, 6)]


def test_quest_xp_without_level_change_does_not_grant_levelup(monkeypatch):
    from bottyrpg.cogs.adventure import rpgtools

    monkeypatch.setattr(rpgtools, "xptolevel", lambda xp: 6)
    calls = []

    class Pool:
        async def fetchval(self, query, user_id):
            return 123

    class Bot:
        pool = Pool()

        async def process_levelup(self, *args):
            calls.append(args)

    ctx = SimpleNamespace(author=SimpleNamespace(id=42))
    assert asyncio.run(process_quest_levelup(Bot(), ctx, old_level=6)) == 6
    assert calls == []
