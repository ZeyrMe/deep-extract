from __future__ import annotations

from ..models import ContentBlock


def pages(blocks: list[ContentBlock], chars: int, max_pages: int = 12) -> list[list[ContentBlock]]:
    result: list[list[ContentBlock]] = []
    current: list[ContentBlock] = []
    length = 0
    for block in blocks:
        size = len(block.text) if block.kind == "text" else 120
        if current and length + size > chars:
            result.append(current)
            current, length = [], 0
        current.append(block)
        length += size
    if current:
        result.append(current)
    return result[:max_pages] or [[]]
