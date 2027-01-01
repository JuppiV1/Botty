from bottyrpg.cogs.quests import Quests, RANKS, RANK_DATA


def test_quest_rank_weights_total_one_hundred_percent():
    assert sum(rank[1] for rank in RANKS) == 100


def test_quest_rank_requirements_increase_with_rank():
    requirements = [rank[2] for rank in RANKS]
    difficulties = [rank[3] for rank in RANKS]
    assert requirements == sorted(requirements)
    assert difficulties == sorted(difficulties)
    assert requirements[0] == 1
    assert requirements[-1] == 30


def test_higher_quest_ranks_have_better_rewards():
    rewards = [
        Quests._rewards(rank, RANK_DATA[rank][3], RANK_DATA[rank][4])
        for rank, *_ in RANKS
    ]
    assert all(
        later_gold >= earlier_gold and later_xp >= earlier_xp
        for (earlier_gold, earlier_xp), (later_gold, later_xp)
        in zip(rewards, rewards[1:])
    )


def test_quest_rank_encounter_weights_fall_for_higher_ranks():
    weights = [rank[1] for rank in RANKS]
    assert weights == sorted(weights, reverse=True)


class _FakeQuestConnection:
    """Small asyncpg-shaped test double for quest transaction behaviour."""

    def __init__(self, quests):
        self.quests = quests
        self.money = 0
        self.xp = 0

    def acquire(self):
        return self

    def transaction(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def fetchval(self, query, *args):
        if "COUNT(*)" in query:
            user_id = args[0]
            return sum(q["user_id"] == user_id and q["status"] == "active" for q in self.quests)
        if "RETURNING id" in query:
            quest_id, progress = args
            quest = next(q for q in self.quests if q["id"] == quest_id)
            if quest["status"] != "active":
                return None
            quest["progress"] = progress
            quest["status"] = "completed"
            return quest_id
        raise AssertionError(f"Unexpected fetchval query: {query}")

    async def fetch(self, query, *args):
        user_id, difficulty = args
        return [
            dict(q) for q in self.quests
            if q["user_id"] == user_id
            and q["status"] == "active"
            and q["min_difficulty"] <= difficulty
        ]

    async def execute(self, query, *args):
        if "UPDATE profile" in query:
            gold, xp, _user_id = args
            self.money += gold
            self.xp += xp
            return "UPDATE 1"
        if "SET progress=$2" in query:
            quest_id, progress = args
            quest = next(q for q in self.quests if q["id"] == quest_id)
            if quest["status"] == "active":
                quest["progress"] = progress
            return "UPDATE 1"
        raise AssertionError(f"Unexpected execute query: {query}")


def test_database_active_quest_limit_is_two():
    import asyncio

    from bottyrpg.cogs.quests import Quests

    conn = _FakeQuestConnection([
        {"id": 1, "user_id": 7, "status": "active"},
        {"id": 2, "user_id": 7, "status": "active"},
        {"id": 3, "user_id": 8, "status": "active"},
    ])

    assert asyncio.run(Quests._has_quest_capacity(conn, 7)) is False
    assert asyncio.run(Quests._has_quest_capacity(conn, 8)) is True


def test_database_quest_progress_and_reward_are_applied_only_once():
    import asyncio
    from types import SimpleNamespace

    from bottyrpg.cogs.quests import Quests

    conn = _FakeQuestConnection([{
        "id": 12,
        "user_id": 7,
        "status": "active",
        "min_difficulty": 3,
        "target_count": 2,
        "progress": 0,
        "reward_gold": 125,
        "reward_xp": 900,
    }])
    quests = Quests(SimpleNamespace(pool=conn))

    first = asyncio.run(quests.record_adventure(7, 3))
    assert first == []
    assert conn.quests[0]["progress"] == 1
    assert conn.money == 0
    assert conn.xp == 0

    second = asyncio.run(quests.record_adventure(7, 3))
    assert second == [(12, 125, 900)]
    assert conn.quests[0]["status"] == "completed"
    assert conn.money == 125
    assert conn.xp == 900

    third = asyncio.run(quests.record_adventure(7, 3))
    assert third == []
    assert conn.money == 125
    assert conn.xp == 900


def test_database_adventure_below_required_difficulty_does_not_advance():
    import asyncio
    from types import SimpleNamespace

    from bottyrpg.cogs.quests import Quests

    conn = _FakeQuestConnection([{
        "id": 13,
        "user_id": 7,
        "status": "active",
        "min_difficulty": 5,
        "target_count": 1,
        "progress": 0,
        "reward_gold": 200,
        "reward_xp": 1000,
    }])
    quests = Quests(SimpleNamespace(pool=conn))

    assert asyncio.run(quests.record_adventure(7, 4)) == []
    assert conn.quests[0]["progress"] == 0
    assert conn.money == 0
    assert conn.xp == 0
