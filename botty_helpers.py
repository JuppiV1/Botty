"""Small, dependency-light helpers used by Botty's Discord message handler."""

import re

def clean_output(text):
    """Strip out internal model thinking blocks from deep reasoning models."""
    return re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()


def fix_mention(text, user_id, username):
    """Clean up and format mentions nicely in bot replies."""
    fixed = re.sub(r'@' + re.escape(username), f'<@{user_id}>', text, flags=re.IGNORECASE)
    fixed = re.sub(r'@insertusername', f'<@{user_id}>', fixed, flags=re.IGNORECASE)
    fixed = re.sub(r'^to\s+@?' + re.escape(username) + r'[\s:,-]*', '', fixed, flags=re.IGNORECASE).strip()
    fixed = re.sub(r'^to\s+<@\d+>[\s:,-]*', '', fixed, flags=re.IGNORECASE).strip()
    return fixed.lstrip(':').strip()

def split_message(text, limit=1900):
    """Split text into Discord-sized chunks without breaking ``` code blocks.
    If a split lands inside a code block, the chunk is closed and the next one reopens it."""
    chunks = []
    open_lang = None  # language of a code fence carried over from the previous chunk
    while text:
        prefix = f"```{open_lang}\n" if open_lang is not None else ""
        if len(prefix) + len(text) <= limit:
            chunks.append(prefix + text)
            break
        room = limit - len(prefix) - 4  # leave space for a closing fence
        cut = text.rfind("\n\n", 0, room)
        if cut < room // 2:
            cut = text.rfind("\n", 0, room)
        if cut < room // 2:
            cut = text.rfind(" ", 0, room)
        if cut < room // 2:
            cut = room
        body = prefix + text[:cut]
        text = text[cut:].lstrip("\n")

        in_code, lang = False, ""
        for line in body.split("\n"):
            if line.startswith("```"):
                in_code = not in_code
                lang = line[3:].strip() if in_code else ""
        if in_code:
            body += "\n```"
            open_lang = lang
        else:
            open_lang = None
        chunks.append(body)
    return chunks


def build_rpg_roast_context(profile, equipped_items=()):
    """Format trusted, structured BottyRPG fields for the AI roast feature."""
    def value(row, key, default="unknown"):
        try:
            result = row[key]
        except (KeyError, TypeError):
            result = default
        return default if result is None else result

    classes = value(profile, "class", ())
    if isinstance(classes, str):
        classes = [classes]
    classes_text = ", ".join(str(item) for item in classes if item) or "No Class"
    race = str(value(profile, "race"))
    god = str(value(profile, "god", "None") or "None")
    lines = [
        f"XP: {value(profile, 'xp', 0)}",
        f"Money: {value(profile, 'money', 0)}",
        f"PvP wins: {value(profile, 'pvpwins', 0)}",
        f"Deaths: {value(profile, 'deaths', 0)}",
        f"Completed adventures: {value(profile, 'completed', 0)}",
        f"Race: {race[:40]}",
        f"Class: {classes_text[:120]}",
        f"God: {god[:40]}",
    ]

    gear = list(equipped_items or ())[:6]
    total_damage = sum(float(item["damage"] or 0) for item in gear)
    total_armor = sum(float(item["armor"] or 0) for item in gear)
    lines.append(f"Equipped item count: {len(gear)}")
    lines.append(f"Total equipped damage: {total_damage:g}")
    lines.append(f"Total equipped armor: {total_armor:g}")
    return "\n".join(lines)



def resolve_ai_question(
    content: str,
    *,
    bot_mentioned: bool,
    chat_mode_enabled: bool,
    mention_tokens=(),
):
    """Only accept an explicit Botty mention or a user's enabled /con session."""
    if bot_mentioned:
        question = content
        for token in mention_tokens:
            question = question.replace(token, "")
        return question.strip() or None
    if chat_mode_enabled:
        return content.strip() or None
    return None
