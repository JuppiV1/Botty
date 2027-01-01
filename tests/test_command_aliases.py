import pytest

from bottyrpg.utils.command_aliases import rewrite_spaced_command


@pytest.mark.parametrize(
    ("message", "names", "expected"),
    [
        ("b trial members", {"trialmembers"}, "btrialmembers"),
        ("b trial attack ABC123", {"trialattack"}, "btrialattack ABC123"),
        ("b hunt monsters status", {"huntmonstersstatus", "hunt"}, "bhuntmonstersstatus"),
        ("b help", {"help"}, "bhelp"),
        ("b unknown phrase", {"help"}, "b unknown phrase"),
        ("hello there", {"hello"}, "hello there"),
    ],
)
def test_rewrite_spaced_command(message, names, expected):
    assert rewrite_spaced_command(message, "b", names) == expected


def test_rewrite_is_case_insensitive():
    assert rewrite_spaced_command("B TRIAL ATTACK CODE", "b", {"trialattack"}) == "btrialattack CODE"