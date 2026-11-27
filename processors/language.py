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
        "latin": len(re.findall(r"[A-Za-z]", clean)),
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


async def translate(plugin, text: str, *, enabled: bool, threshold: int = 1000) -> str:
    if not enabled or language(text) in {"zh", "unknown"} or not text.strip():
        return text
    result = await plugin.ctx.llm.generate(
        [
            {
                "role": "system",
                "content": "将输入翻译成简洁、自然的简体中文，保留专有名词、链接和代码。只返回译文。",
            },
            {"role": "user", "content": text[: max(threshold, 12000)]},
        ],
        max_tokens=min(6000, max(500, len(text) * 2)),
    )
    return str(result.get("response") or text)
