from __future__ import annotations

import re
from dataclasses import dataclass

CHUNK_CHARS = 650
BOUNDARIES = (re.compile(r"\n+"), re.compile(r"[。！？；]+|[.!?;](?=\s)"), re.compile(r"\s+"))


@dataclass(slots=True)
class CardBlock:
    text: str = ""
    image: bytes = b""
    height: int = 0


def text_chunks(text):
    start = 0
    while len(text) - start > CHUNK_CHARS:
        end = start + CHUNK_CHARS
        for pattern in BOUNDARIES:
            boundaries = list(pattern.finditer(text, start + CHUNK_CHARS // 2, end))
            if boundaries:
                end = boundaries[-1].end()
                break
        yield CardBlock(text=text[start:end])
        start = end
    if start < len(text):
        yield CardBlock(text=text[start:])


def paginate(blocks, max_pages, budget=1350):
    pages = [[]]
    height = 0
    for block in blocks:
        chunks = [block] if block.image else text_chunks(block.text)
        for chunk in chunks:
            size = (
                min(chunk.height, 900) + 24
                if chunk.image
                else (len(chunk.text) // 30 + chunk.text.count("\n") + 1) * 35 + 12
            )
            if pages[-1] and height + size > budget:
                if len(pages) == max_pages:
                    return pages, True
                pages.append([])
                height = 0
            pages[-1].append(chunk)
            height += size
    return pages, False
