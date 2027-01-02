from botty_helpers import clean_output, fix_mention, split_message


def test_clean_output_removes_thinking_blocks():
    assert clean_output("hello <think>hidden</think> world") == "hello  world"


def test_fix_mention_escapes_username_regex():
    assert fix_mention("hi @user.name", 1234, "user.name") == "hi <@1234>"


def test_fix_mention_removes_address_prefix():
    assert fix_mention("to @Botty: hello", 1234, "Botty") == "hello"


def test_split_message_respects_limit():
    chunks = split_message(("word " * 1000).strip(), limit=200)
    assert len(chunks) > 1
    assert all(len(chunk) <= 200 for chunk in chunks)


def test_split_message_preserves_code_fences():
    fence = chr(96) * 3
    chunks = split_message(fence + "python\n" + "print('botty')\n" * 80 + fence, limit=100)
    assert len(chunks) > 1
    assert all(len(chunk) <= 100 and chunk.count(fence) % 2 == 0 for chunk in chunks)


def test_build_rpg_roast_context_includes_profile_and_equipment():
    from botty_helpers import build_rpg_roast_context

    profile = {
        "xp": 4200,
        "money": 150,
        "pvpwins": 3,
        "deaths": 8,
        "completed": 2,
        "class": ["Warrior", "Mage"],
        "race": "Dwarf",
        "god": "Ares",
    }
    items = [{"damage": 12, "armor": 0}, {"damage": 3, "armor": 4}]

    result = build_rpg_roast_context(profile, items)

    assert "XP: 4200" in result
    assert "PvP wins: 3" in result
    assert "Race: Dwarf" in result
    assert "Class: Warrior, Mage" in result
    assert "Equipped item count: 2" in result
    assert "Total equipped damage: 15" in result
    assert "Total equipped armor: 4" in result


def test_build_rpg_roast_context_handles_missing_equipment_and_null_values():
    from botty_helpers import build_rpg_roast_context

    result = build_rpg_roast_context({"xp": None, "class": None, "race": None}, [])

    assert "XP: 0" in result
    assert "Class: No Class" in result
    assert "Race: unknown" in result
    assert "Equipped item count: 0" in result



def test_ai_does_not_answer_prefix_messages_without_mention_or_con():
    from botty_helpers import resolve_ai_question

    assert resolve_ai_question(
        "b what is this", bot_mentioned=False, chat_mode_enabled=False
    ) is None
    assert resolve_ai_question(
        "ordinary chat", bot_mentioned=False, chat_mode_enabled=False
    ) is None


def test_ai_answers_only_after_mention_or_con():
    from botty_helpers import resolve_ai_question

    assert resolve_ai_question(
        "<@123> hello", bot_mentioned=True, chat_mode_enabled=False,
        mention_tokens=("<@123>", "<@!123>"),
    ) == "hello"
    assert resolve_ai_question(
        "talk to me", bot_mentioned=False, chat_mode_enabled=True
    ) == "talk to me"
