from __future__ import annotations

import base64

from .paginator import pages
from .templates import card


async def render_cards(plugin, doc, *, chars, max_pages, summary=""):
    chunks = pages(doc.blocks or [], chars, max_pages)
    output = []
    for index, chunk in enumerate(chunks, 1):
        result = await plugin.ctx.render.html2png(
            card(doc, chunk, index, len(chunks), summary), allow_network=False
        )
        if isinstance(result, dict) and result.get("image_base64"):
            path = plugin.cache.root / "cards" / f"{doc.doc_id}_p{index}.png"
            path.write_bytes(base64.b64decode(result["image_base64"]))
            output.append(path)
    return output
