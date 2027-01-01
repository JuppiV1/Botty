import asyncio
from contextlib import asynccontextmanager

import pytest
from types import SimpleNamespace

pytest.importorskip("discord")

from bottyrpg.cogs.community_raid import (
    MAX_ROUNDS,
    SHOP,
    CommunityRaids,
    calculate_player_damage,
    build_final_contributions,
    resolve_trial_round,
)


def test_trial_shop_only_offers_existing_profile_boosters():
    assert set(SHOP) == {"time", "luck", "money"}
    assert {item["column"] for item in SHOP.values()} == {
        "time_booster", "luck_booster", "money_booster",
    }


def test_trial_shop_prices_are_positive():
    assert all(item["price"] > 0 for item in SHOP.values())


def test_trial_damage_uses_attack_defense_and_level():
    class FixedRandom:
        @staticmethod
        def uniform(low, high):
            return 1.0

    weak = calculate_player_damage(1, 0, 1, FixedRandom)
    strong = calculate_player_damage(10, 5, 20, FixedRandom)
    assert strong > weak > 0


def test_trial_round_cannot_leave_negative_hp():
    assert resolve_trial_round(50, {1: 100, 2: 25}) == 0


def test_final_trial_contributions_fit_discord_embed_field_limit():
    contributions = {user_id: 100_000 - user_id for user_id in range(100, 130)}
    value = build_final_contributions(contributions, won=True)
    assert len(value) <= 1024
    assert value.count("<@") <= 15
    assert "medals" in value


class FakeConn:
    def __init__(self):
        self.executed = []

    async def execute(self, query, *args):
        self.executed.append((query, args))
        return "UPDATE 1"

    async def fetchval(self, query, *args):
        self.executed.append((query, args))
        return 88

    @asynccontextmanager
    async def transaction(self):
        yield


class FakePool:
    def __init__(self, participants):
        self.participants = participants
        self.conn = FakeConn()

    async def fetch(self, query, *args):
        return [{"user_id": uid} for uid in self.participants]

    async def execute(self, query, *args):
        self.conn.executed.append((query, args))
        return "UPDATE 1"

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


class FakeMessage:
    def __init__(self, fail_first_edit=False):
        self.edits = []
        self.fail_first_edit = fail_first_edit

    async def edit(self, **kwargs):
        if self.fail_first_edit:
            self.fail_first_edit = False
            raise __import__('discord').HTTPException(
                SimpleNamespace(status=500, reason='test failure'), 'edit failed'
            )
        self.edits.append(kwargs)


class FakeView:
    def __init__(self):
        self.children = [type("Button", (), {"disabled": False})()]

    def stop(self):
        self.stopped = True


class FakeContext:
    def __init__(self):
        self.sent = []

    async def send(self, message):
        self.sent.append(message)


@pytest.mark.parametrize("boss_hp, expected_win", [(100, True), (10**9, False)])
def test_full_trial_battle_awards_only_on_victory(monkeypatch, boss_hp, expected_win):
    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)

    async def scenario():
        pool = FakePool([101, 202])
        bot = type("BotStub", (), {"pool": pool})()
        cog = CommunityRaids(bot)
        cog.active_trial_id = 77
        cog.signup_open = True
        cog._load_combat_stats = lambda user_id: None

        async def fake_stats(user_id):
            return (10, 10.0, 5.0)

        cog._load_combat_stats = fake_stats
        # Fixed damage: each participant deals 50 + 250 + 15 + 20 = 335 per round.
        message = FakeMessage()
        view = FakeView()
        ctx = FakeContext()
        await cog._run_trial(ctx, 77, "Test Wyrm", boss_hp, 1, view, message)

        assert view.stopped
        assert view.children[0].disabled
        assert len(message.edits) <= MAX_ROUNDS + 2
        assert message.edits[-1]["embed"].title.startswith("🏆" if expected_win else "💀")
        medal_writes = [
            entry for entry in pool.conn.executed
            if "INSERT INTO botty_raid_medals" in entry[0]
        ]
        assert bool(medal_writes) is expected_win
        history_update = [
            entry for entry in pool.conn.executed
            if "UPDATE botty_raid_history SET won" in entry[0]
        ]
        assert history_update and history_update[0][1][0] is expected_win
        assert cog.active_trial_id is None

    asyncio.run(scenario())


def test_trial_keeps_battling_after_round_message_edit_http_error(monkeypatch):
    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)

    async def scenario():
        pool = FakePool([101])
        cog = CommunityRaids(type("BotStub", (), {"pool": pool})())
        cog.active_trial_id = 77
        cog.signup_open = True

        async def fake_stats(_user_id):
            return (10, 10.0, 5.0)

        cog._load_combat_stats = fake_stats
        message = FakeMessage(fail_first_edit=True)
        await cog._run_trial(FakeContext(), 77, "Test Wyrm", 100, 1, FakeView(), message)
        assert message.edits
        assert message.edits[-1]["embed"].title.startswith("🏆")
        assert any("INSERT INTO botty_raid_medals" in query for query, _ in pool.conn.executed)
        assert cog.active_trial_id is None

    asyncio.run(scenario())


def test_failed_trial_spawn_send_releases_active_state():
    class FailingSpawnContext:
        guild = type("Guild", (), {"id": 1})()
        channel = type("Channel", (), {"id": 2})()

        async def send(self, **kwargs):
            raise RuntimeError("Discord send failed")

    async def scenario():
        pool = FakePool([])
        cog = CommunityRaids(type("BotStub", (), {"pool": pool})())
        with pytest.raises(RuntimeError, match="Discord send failed"):
            await CommunityRaids.trial_spawn.callback(
                cog, FailingSpawnContext(), "A" * 500, 100
            )
        assert cog.active_trial_id is None
        assert cog.signup_open is False
        assert cog.trial_task is None
        assert any(
            "SET status='interrupted'" in query for query, _ in pool.conn.executed
        )

    asyncio.run(scenario())
