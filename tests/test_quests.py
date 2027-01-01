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
