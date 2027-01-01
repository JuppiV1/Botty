import pytest

from bottyrpg.utils.command_aliases import is_command_message, rewrite_spaced_command


@pytest.mark.parametrize(
    ("message", "names", "expected"),
    [
        ("b trial spawn", {"trialspawn"}, "btrialspawn"),
        ("b trial attack ABC123", {"trialattack"}, "btrialattack ABC123"),
        ("b hunt monsters status", {"huntmonstersstatus", "hunt"}, "bhuntmonstersstatus"),
        ("b trial stamina", {"trialstamina"}, "btrialstamina"),
        ("b help", {"help"}, "bhelp"),
        ("b unknown phrase", {"help"}, "b unknown phrase"),
        ("hello there", {"hello"}, "hello there"),
    ],
)
def test_rewrite_spaced_command(message, names, expected):
    assert rewrite_spaced_command(message, "b", names) == expected


def test_rewrite_preserves_multiline_and_repeated_whitespace():
    message = "b talk   first line\n\n  second line\tthird"
    assert rewrite_spaced_command(message, "b", {"talk"}) == "btalk   first line\n\n  second line\tthird"


def test_rewrite_preserves_whitespace_after_spaced_command():
    message = "b trial attack   ABC123\n  extra"
    assert rewrite_spaced_command(message, "b", {"trialattack"}) == "btrialattack   ABC123\n  extra"


def test_rewrite_is_case_insensitive():
    assert rewrite_spaced_command("B TRIAL ATTACK CODE", "b", {"trialattack"}) == "btrialattack CODE"


@pytest.mark.asyncio
async def test_on_message_command_gate_skips_ai_for_spaced_command():
    class FakeContext:
        valid = True

    class FakeBot:
        async def get_context(self, message):
            return FakeContext()

    assert await is_command_message(FakeBot(), object()) is True