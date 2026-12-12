from __future__ import annotations

import re
from dataclasses import dataclass

CHUNK_CHARS = 650
BOUNDARIES = (re.compile(r"\n+"), re.compile(r"[。！？；]+|[.!?;](?=\s)"), re.compile(r"\s+"))


@dataclass(slots=True)
class CardBlock:
    text: str = ""
    image: bytes = b""
    images: tuple[bytes, ...] = ()
    comments: tuple[dict, ...] = ()
    height: int = 0
    kind: str = "text"
    title: str = ""
    meta: str = ""
    duration: str = ""
    is_hero: bool = False
    total_images: int = 0
    faded: bool = False
    lang: str = ""
    start_line: int = 1
    highlight_lines: tuple[int, int] = (0, 0)
    as_markdown: bool = False


def text_chunks(text, *, kind="text", title="", meta=""):
    start = 0
    first = True
    while len(text) - start > CHUNK_CHARS:
        end = start + CHUNK_CHARS
        for pattern in BOUNDARIES:
            boundaries = list(pattern.finditer(text, start + CHUNK_CHARS // 2, end))
            if boundaries:
                end = boundaries[-1].end()
                break
        chunk_title = title if first else (f"{title}（续）" if title else "")
        yield CardBlock(text=text[start:end], kind=kind, title=chunk_title, meta=meta if first else "")
        start = end
        first = False
    if start < len(text):
        chunk_title = title if first else (f"{title}（续）" if title else "")
        yield CardBlock(text=text[start:], kind=kind, title=chunk_title, meta=meta if first else "")


def paginate(blocks, max_pages, budget=1350):
    pages = [[]]
    height = 0
    for block in blocks:
        chunks = (
            [block]
            if (block.image or block.images or block.comments or block.kind == "code")
            else list(text_chunks(block.text, kind=block.kind, title=block.title, meta=block.meta))
        )
        for chunk in chunks:
            if chunk.comments:
                size = len(chunk.comments) * 76 + 44
            elif chunk.images:
                size = 380
            elif chunk.image:
                size = min(chunk.height, 900) + 24
            else:
                extra = 56 if chunk.title else 12
                if chunk.kind == "comments":
                    extra += 24
                size = (len(chunk.text) // 30 + chunk.text.count("\n") + 1) * 35 + extra
            if pages[-1] and height + size > budget:
                if len(pages) == max_pages:
                    return pages, True
                pages.append([])
                height = 0
            pages[-1].append(chunk)
            height += size
    return pages, False
