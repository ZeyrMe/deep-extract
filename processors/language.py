from __future__ import annotations

import re

URL = re.compile(r"https?://\S+|[@#][\w.-]+|```.*?```|`[^`]+`", re.S)


def language(text: str) -> str:
    clean = URL.sub(" ", text or "")
    if not clean.strip():
        return "unknown"
    counts = {
        "ja": len(re.findall(r"[\u3040-\u30ff]", clean)),
        "ko": len(re.findall(r"[\uac00-\ud7af]", clean)),
        "zh": len(re.findall(r"[\u3400-\u9fff]", clean)),
    }
    if counts["ko"] >= 2:
        return "ko"
    if counts["ja"] >= 2:
        return "ja"
    letters = sum(character.isalpha() for character in clean)
    if counts["zh"] and counts["zh"] >= 0.3 * letters:
        return "zh"
    if letters >= 3:
        return "foreign"
    return "unknown"
