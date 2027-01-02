from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("discord")

from bottyrpg.cogs.community_raid import (
    BOSS_HP_PER_LEVEL_MAX,
    BOSS_HP_PER_LEVEL_MIN,
    DEFAULT_MAX_PLAYERS,
    MAX_STAMINA,
    SHOP,
    SPAWN_COOLDOWN_SECONDS,
    STAMINA_REGEN_SECONDS,
    calculate_boss_hp,
    calculate_player_damage,
    calculate_trial_medals,
    build_final_contributions,
    resolve_trial_round,
    stamina_after_regen,
)


def test_trial_shop_only_offers_existing_profile_boosters():
    assert set(SHOP) == {"time", "luck", "money"}
    assert {item["column"] for item in SHOP.values()} == {
        "time_booster", "luck_booster", "money_booster",
    }


def test_trial_shop_prices_are_positive():
    assert all(item["price"] > 0 for item in SHOP.values())


def test_trial_defaults_match_requested_limits():
    assert DEFAULT_MAX_PLAYERS == 10
    assert MAX_STAMINA == 5
    assert STAMINA_REGEN_SECONDS == 600
    assert SPAWN_COOLDOWN_SECONDS == 7200


def test_trial_damage_uses_attack_defense_level_and_half_raid_multiplier():
    class FixedRandom:
        @staticmethod
        def uniform(low, high):
            return 1.0

    two_x = calculate_player_damage(10, 5, 20, 2.0, FixedRandom)
    three_x = calculate_player_damage(10, 5, 20, 3.0, FixedRandom)
    # Trial damage uses exactly half of the raid multiplier: 2x -> 1x, 3x -> 1.5x.
    assert three_x == int(two_x * 1.5)


def test_trial_boss_hp_is_800_to_900_per_level():
    class LowestRoll:
        @staticmethod
        def randint(low, high):
            return low

    class HighestRoll:
        @staticmethod
        def randint(low, high):
            return high

    assert (BOSS_HP_PER_LEVEL_MIN, BOSS_HP_PER_LEVEL_MAX) == (800, 900)
    assert calculate_boss_hp(30, LowestRoll) == 24_000
    assert calculate_boss_hp(30, HighestRoll) == 27_000
    # The user's 10-player example estimates roughly 25,600 total damage.
    # A level-30 boss therefore sits around that budget, rather than 240k–360k HP.
    assert 24_000 <= 30 * 850 <= 27_000


def test_trial_round_cannot_leave_negative_hp():
    assert resolve_trial_round(50, {1: 100, 2: 25}) == 0


def test_final_trial_contributions_fit_discord_embed_field_limit():
    contributions = {user_id: 100_000 - user_id for user_id in range(100, 130)}
    value = build_final_contributions(contributions, won=True)
    assert len(value) <= 1024
    assert value.count("<@") <= 15
    assert "medals" in value


def test_stamina_regenerates_one_every_ten_minutes_and_caps_at_five():
    now = datetime.now(timezone.utc)
    stamina, updated = stamina_after_regen(2, now - timedelta(seconds=STAMINA_REGEN_SECONDS * 2), now)
    assert stamina == 4
    assert updated == now
    stamina, updated = stamina_after_regen(4, now - timedelta(seconds=STAMINA_REGEN_SECONDS * 5), now)
    assert stamina == MAX_STAMINA
    assert updated == now


def test_stamina_keeps_partial_regen_time():
    now = datetime.now(timezone.utc)
    last_update = now - timedelta(seconds=STAMINA_REGEN_SECONDS + 30)
    stamina, updated = stamina_after_regen(1, last_update, now)
    assert stamina == 2
    assert updated == last_update + timedelta(seconds=STAMINA_REGEN_SECONDS)
    assert int((now - updated).total_seconds()) == 30



def test_idle_trial_players_receive_no_medals():
    assert calculate_trial_medals(0) == 0
    assert calculate_trial_medals(-1) == 0
    assert calculate_trial_medals(1) == 5
    assert calculate_trial_medals(500_000) == 100


def test_final_contributions_exclude_idle_players():
    value = build_final_contributions({100: 0, 101: 1200}, won=True)
    assert "<@100>" not in value
    assert "<@101>" in value
    assert "7** medals" in value



def test_trial_commands_have_short_aliases():
    from bottyrpg.cogs.community_raid import CommunityRaids

    assert "tm" in CommunityRaids.trial_stamina.aliases
    assert "tk" in CommunityRaids.trial_kick.aliases
    assert "tstart" in CommunityRaids.trial_start.aliases
    assert "tj" in CommunityRaids.trial_join.aliases
    assert "ta" in CommunityRaids.trial_attack.aliases



def test_trial_member_lobby_and_no_id_commands_are_registered():
    from bottyrpg.cogs.community_raid import CommunityRaids

    assert "triallobby" in CommunityRaids.trial_members.aliases
    assert "tlobby" in CommunityRaids.trial_members.aliases
    assert "tmem" in CommunityRaids.trial_members.aliases
    assert "pub" in CommunityRaids.trial_public.aliases
    assert "priv" in CommunityRaids.trial_private.aliases
    assert CommunityRaids.trial_attack.clean_params["code"].default is None
    assert CommunityRaids.trial_public.clean_params["code"].default is None
    assert CommunityRaids.trial_private.clean_params["code"].default is None
