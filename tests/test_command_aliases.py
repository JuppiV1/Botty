import asyncio

import pytest

from bottyrpg.utils.command_aliases import process_commands_and_check, rewrite_spaced_command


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


def test_on_message_command_gate_skips_ai_for_spaced_command():
    class FakeContext:
        valid = True

    class FakeBot:
        def __init__(self):
            self.processed = False

        async def process_commands(self, message):
            self.processed = True

        async def get_context(self, message):
            return FakeContext()

    bot = FakeBot()
    assert asyncio.run(process_commands_and_check(bot, object())) is True
    assert bot.processed is True


def test_short_unique_prefix_resolves_and_ambiguous_prefix_does_not():
    assert rewrite_spaced_command("b he", "b", {"help", "create"}) == "bhelp"
    assert rewrite_spaced_command("b cr", "b", {"create", "crates"}) == "b cr"


def test_trial_readable_and_short_forms_resolve_to_real_commands():
    names = {name: name for name in {
        "trial", "trialspawn", "trialjoin", "trials", "trialmembers",
        "trialattack", "trialpublic", "trialprivate",
    }}
    names.update({
        "triallobby": "trialmembers", "tlobby": "trialmembers",
        "tmem": "trialmembers", "ta": "trialattack",
        "pub": "trialpublic", "priv": "trialprivate",
        "trialpub": "trialpublic", "trialpriv": "trialprivate",
    })
    assert rewrite_spaced_command("b trial", "b", names) == "btrial"
    assert rewrite_spaced_command("b trial lobby", "b", names) == "btrialmembers"
    assert rewrite_spaced_command("b trial members", "b", names) == "btrialmembers"
    assert rewrite_spaced_command("b trial pub", "b", names) == "btrialpublic"
    assert rewrite_spaced_command("b trial priv", "b", names) == "btrialprivate"
    assert rewrite_spaced_command("b pub", "b", names) == "btrialpublic"
    assert rewrite_spaced_command("b priv", "b", names) == "btrialprivate"
    assert rewrite_spaced_command("b ta", "b", names) == "btrialattack"


def test_unknown_trial_subcommand_still_resolves_to_trial_root_not_ai():
    names = {"trial", "trialspawn", "trialmembers"}
    assert rewrite_spaced_command("b trial nonsense", "b", names) == "btrial nonsense"



def test_short_aliases_are_registered_for_root_and_nested_commands():
    from bottyrpg.utils.command_aliases import register_short_aliases

    class FakeCommand:
        def __init__(self, name):
            self.name = name
            self.aliases = []

    class FakeContainer:
        def __init__(self, commands):
            self.commands = commands
            self.all_commands = {command.name: command for command in commands}

    create = FakeCommand("create")
    crates = FakeCommand("crates")
    spawn = FakeCommand("spawn")
    status = FakeCommand("status")
    group = FakeContainer([spawn, status])
    group.name = "trial"
    group.aliases = []
    group.all_commands["spawn"] = spawn
    group.all_commands["status"] = status
    group.commands = [spawn, status]

    root = FakeContainer([create, crates, group])
    register_short_aliases(root)

    assert root.all_commands["cre"] is create
    assert root.all_commands["cra"] is crates
    assert group.all_commands["sp"] is spawn
    assert group.all_commands["st"] is status
    assert "cre" in create.aliases
    assert "sp" in spawn.aliases



def test_commands_without_unique_prefixes_still_get_short_aliases():
    from bottyrpg.utils.command_aliases import register_short_aliases

    class FakeCommand:
        def __init__(self, name, callback_name):
            self.name = name
            self.aliases = []
            def callback():
                pass

            callback.__name__ = callback_name
            self.callback = callback

    class FakeContainer:
        def __init__(self, commands):
            self.commands = commands
            self.all_commands = {command.name: command for command in commands}

    adventure = FakeCommand("adventure", "adventure")
    adventure_status = FakeCommand("adventurestatus", "adventure_status")
    root = FakeContainer([adventure, adventure_status])

    register_short_aliases(root)

    assert root.all_commands["dv"] is adventure
    assert root.all_commands["as"] is adventure_status
    assert "dv" in adventure.aliases
    assert "as" in adventure_status.aliases



def test_help_formats_compact_commands_from_callback_word_boundaries():
    from botty_help import HelpContext

    class FakeCommand:
        qualified_name = "adventurestatus"
        callback = lambda self: None

    FakeCommand.callback.__name__ = "adventure_status"
    assert HelpContext.readable_command_name(FakeCommand()) == "adventure status"



def test_hunt_short_alias_and_full_name_work_compact_and_spaced():
    names = {"hunt": "hunt", "h": "hunt"}
    assert rewrite_spaced_command("bhunt", "b", names) == "bhunt"
    assert rewrite_spaced_command("b hunt", "b", names) == "bhunt"
    assert rewrite_spaced_command("bh", "b", names) == "bhunt"
    assert rewrite_spaced_command("b h", "b", names) == "bhunt"


def test_short_alias_registration_adds_alias_even_when_legacy_alias_exists():
    from bottyrpg.utils.command_aliases import register_short_aliases

    class FakeCommand:
        def __init__(self, name, aliases=()):
            self.name = name
            self.aliases = list(aliases)

    class FakeContainer:
        def __init__(self, commands):
            self.commands = commands
            self.all_commands = {command.name: command for command in commands}
            for command in commands:
                for alias in command.aliases:
                    self.all_commands[alias] = command

    hunt = FakeCommand("hunt", aliases=["hunting"])
    create = FakeCommand("create")
    root = FakeContainer([hunt, create])
    register_short_aliases(root)

    assert root.all_commands["h"] is hunt
    assert "hunting" in hunt.aliases
    assert any(alias != "hunting" and len(alias) < len(hunt.name) for alias in hunt.aliases)
    assert all(any(len(alias) < len(command.name) for alias in command.aliases) for command in root.commands)
