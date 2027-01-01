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
