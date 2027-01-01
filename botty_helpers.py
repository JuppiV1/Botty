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
