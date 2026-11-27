from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class CardBlock:
    text: str = ""
    image: bytes = b""
    height: int = 0


def paginate(blocks, max_pages, budget=1350):
    pages = [[]]
    height = 0
    for block in blocks:
        chunks = (
            [block]
            if block.image
            else [
                CardBlock(text=block.text[position : position + 650])
                for position in range(0, len(block.text), 650)
            ]
        )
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
