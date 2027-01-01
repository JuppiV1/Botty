import pytest

pytest.importorskip("discord")

from bottyrpg.cogs.community_raid import SHOP


def test_raid_shop_only_offers_existing_profile_boosters():
    assert set(SHOP) == {"time", "luck", "money"}
    assert {item["column"] for item in SHOP.values()} == {
        "time_booster",
        "luck_booster",
        "money_booster",
    }


def test_raid_shop_prices_are_positive():
    assert all(item["price"] > 0 for item in SHOP.values())
