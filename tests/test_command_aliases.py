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
    assert rewrite_spaced_command("b h", "b", {"help", "create"}) == "bhelp"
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

    assert root.all_commands["d"] is adventure
    assert root.all_commands["as"] is adventure_status
    assert "d" in adventure.aliases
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



def test_command_name_map_supports_nested_compact_and_spaced_forms():
    from types import SimpleNamespace
    from bottyrpg.utils.command_aliases import command_name_map

    group = SimpleNamespace(name="gm", aliases=["g"], parent=None, qualified_name="gm")
    child = SimpleNamespace(
        name="money", aliases=["m"], parent=group, qualified_name="gm money"
    )

    class FakeBot:
        all_commands = {"gm": group, "g": group}

        def walk_commands(self):
            return [group, child]

    names = command_name_map(FakeBot())
    assert names["gm"] is group
    assert names["gmmoney"] == "gm money"
    assert names["gmm"] == "gm money"
    assert rewrite_spaced_command("bgmmoney 100", "b", names) == "bgm money 100"
    assert rewrite_spaced_command("b gm money 100", "b", names) == "bgm money 100"
    assert rewrite_spaced_command("bgmm 100", "b", names) == "bgm money 100"


def test_owner_help_categories_are_not_exposed_in_public_help():
    from types import SimpleNamespace
    from botty_help import HelpContext

    class FakeBot:
        owner_id = 1
        owner_ids = set()
        command_prefix = "b"
        bottyrpg_ready = False

    owner_ctx = SimpleNamespace(bot=FakeBot(), author=SimpleNamespace(id=1))
    public_help = HelpContext(owner_ctx, None)
    owner_help = HelpContext(owner_ctx, None, owner_mode=True)

    assert "owner" not in public_help.botty_sections
    assert "owner" in owner_help.botty_sections



def test_two_character_command_names_still_receive_short_aliases():
    from bottyrpg.utils.command_aliases import register_short_aliases

    class FakeCommand:
        def __init__(self, name):
            self.name = name
            self.aliases = []

    class FakeContainer:
        def __init__(self, commands):
            self.commands = commands
            self.all_commands = {command.name: command for command in commands}

    alpha = FakeCommand("aa")
    alpine = FakeCommand("ab")
    root = FakeContainer([alpha, alpine])
    register_short_aliases(root)

    assert any(len(alias) == 1 for alias in alpha.aliases)
    assert any(len(alias) == 1 for alias in alpine.aliases)
    assert root.all_commands[alpha.aliases[0]] is alpha
    assert root.all_commands[alpine.aliases[0]] is alpine



def test_owner_check_detection_does_not_hide_admin_commands():
    from botty_help import HelpContext

    def owner_check():
        pass

    owner_check.__qualname__ = "is_owner.<locals>.predicate"

    def admin_check():
        pass

    admin_check.__qualname__ = "is_owner_or_admin.<locals>.predicate"

    class FakeCommand:
        parent = None
        cog = None

        def __init__(self, check):
            self.checks = [check]

    assert HelpContext._has_owner_check(FakeCommand(owner_check)) is True
    assert HelpContext._has_owner_check(FakeCommand(admin_check)) is False


def test_owner_help_lists_owner_commands_but_public_help_does_not():
    from types import SimpleNamespace
    from botty_help import HelpContext

    def owner_check():
        pass

    owner_check.__qualname__ = "is_owner.<locals>.predicate"

    class FakeCommand:
        def __init__(self, name, checks=()):
            self.name = name
            self.qualified_name = name
            self.checks = list(checks)
            self.parent = None
            self.cog = None

    mode = FakeCommand("mode", [owner_check])
    clean = FakeCommand("clean")
    ownerhelp = FakeCommand("ownerhelp", [owner_check])

    class FakeBot:
        owner_id = 1
        owner_ids = set()
        command_prefix = "b"
        bottyrpg_ready = False

        def walk_commands(self):
            return [mode, clean, ownerhelp]

        def get_command(self, name):
            return next((cmd for cmd in self.walk_commands() if cmd.name == name), None)

    ctx = SimpleNamespace(bot=FakeBot(), author=SimpleNamespace(id=1))
    public_help = HelpContext(ctx, None)
    owner_help = HelpContext(ctx, None, owner_mode=True)

    assert "owner" not in public_help.botty_sections
    assert {cmd.name for cmd in owner_help.botty_commands("owner")} == {"mode", "ownerhelp"}



@pytest.mark.parametrize(
    ("command_name", "expected"),
    [
        ("adventurestatus", "adventure status"),
        ("activeadventure", "active adventure"),
        ("rpgprofile", "profile"),
        ("highscore", "high score"),
        ("godspawn", "god spawn"),
        ("shophistory", "shop history"),
        ("makegod", "make god"),
        ("ownerhelp", "owner help"),
    ],
)
def test_help_splits_compact_command_names(command_name, expected):
    from botty_help import HelpContext

    class FakeCommand:
        qualified_name = command_name
        callback = lambda self: None

    assert HelpContext.readable_command_name(FakeCommand()) == expected



def test_owner_help_response_is_sent_by_dm_not_to_the_channel():
    from types import SimpleNamespace
    from botty_help import BottyHelp

    class FakeAuthor:
        def __init__(self):
            self.dm_messages = []

        async def send(self, content=None, embed=None):
            self.dm_messages.append(content or embed)
            return "dm-message"

    class FakeMessage:
        def __init__(self):
            self.reactions = []

        async def add_reaction(self, emoji):
            self.reactions.append(emoji)

    class FakeContext:
        def __init__(self):
            self.author = FakeAuthor()
            self.guild = object()
            self.message = FakeMessage()
            self.channel_messages = []

        async def send(self, content=None, embed=None, ephemeral=False):
            self.channel_messages.append(content or embed)
            return "channel-message"

    ctx = FakeContext()
    result = asyncio.run(
        BottyHelp._send_help_response(
            SimpleNamespace(), ctx, True, content="private owner controls"
        )
    )

    assert result == "dm-message"
    assert ctx.author.dm_messages == ["private owner controls"]
    assert ctx.channel_messages == []
    assert ctx.message.reactions == ["📬"]

@pytest.mark.parametrize(
    ("spelling", "expected"),
    [
        ("c", "common"),
        ("common", "common"),
        ("u", "uncommon"),
        ("uncommon", "uncommon"),
        ("r", "rare"),
        ("rare", "rare"),
        ("m", "magic"),
        ("e", "magic"),
        ("epic", "magic"),
        ("magic", "magic"),
        ("l", "legendary"),
        ("legendary", "legendary"),
        ("myst", "mystery"),
        ("mystery", "mystery"),
        ("  COMMON  ", "common"),
    ],
)
def test_crate_rarity_normalizes_every_supported_spelling(spelling, expected):
    from bottyrpg.classes.converters import CrateRarity

    assert CrateRarity.normalize(spelling) == expected


def test_crate_rarity_rejects_unknown_spelling():
    from bottyrpg.classes.converters import CrateRarity, InvalidCrateRarity

    with pytest.raises(InvalidCrateRarity):
        CrateRarity.normalize("mythic")


def test_rpg_profile_has_requested_profile_alias():
    from bottyrpg.cogs.profile import Profile

    assert "profile" in Profile.profile.aliases


def test_profile_help_uses_new_command_name():
    from botty_help import HelpContext

    class FakeCommand:
        qualified_name = "rpgprofile"
        callback = lambda self: None

    assert HelpContext.readable_command_name(FakeCommand()) == "profile"
