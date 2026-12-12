from __future__ import annotations

import re

URL = re.compile(r"https?://\S+|[@#][\w.-]+|```.*?```|`[^`]+`", re.S)
LATIN_WORD_WEIGHT = 1.0 / 0.7
_LATIN_LETTER_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")
_UNIT_TOKEN_RE = re.compile(
    r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]"
    r"|[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:['’_-][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*"
)
_SENTENCE_BREAK_RE = re.compile(r"[。！？；.!?](?:\s|$)")


def _token_weight(token: str) -> float:
    return LATIN_WORD_WEIGHT if _LATIN_LETTER_RE.search(token) else 1.0


def effective_length(text: str) -> int:
    """Measure text length in CJK-equivalent units (Latin words count as 1/0.7 units)."""
    value = text or ""
    if not value.strip():
        return 0
    total = sum(_token_weight(match.group(0)) for match in _UNIT_TOKEN_RE.finditer(value))
    if total == 0:
        return len(value.strip())
    return max(1, int(round(total)))


def truncate_to_units(text: str, max_units: int) -> tuple[str, bool]:
    """Truncate text cleanly to at most ``max_units`` CJK-equivalent units."""
    value = text or ""
    if max_units <= 0 or effective_length(value) <= max_units:
        return value, False
    total = 0.0
    cut = len(value)
    for match in _UNIT_TOKEN_RE.finditer(value):
        weight = _token_weight(match.group(0))
        if total + weight > max_units:
            cut = match.start() if total > 0 else match.end()
            break
        total += weight
    if cut >= len(value):
        return value, False
    window_start = int(cut * 0.85)
    window = value[window_start:cut]
    snapped = cut
    for sep in ("\n\n", "\n"):
        idx = window.rfind(sep)
        if idx > 0:
            snapped = window_start + idx
            break
    else:
        breaks = list(_SENTENCE_BREAK_RE.finditer(window))
        if breaks:
            snapped = window_start + breaks[-1].end()
    result = value[:snapped].rstrip()
    if not result:
        result = value[:cut].rstrip()
    return result, True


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
