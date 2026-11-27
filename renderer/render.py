from __future__ import annotations

import asyncio
import base64
import hashlib
import io

from PIL import Image, ImageChops, ImageDraw

from .paginator import paginate
from .templates import card


def split_tall(raw):
    with Image.open(io.BytesIO(raw)) as original:
        if original.height <= 4000:
            return [raw]
        image = original.convert("RGB")
    sample = image.resize((max(12, image.width // 12), image.height))
    output = []
    top = 0
    while top < image.height:
        bottom = min(top + 3700, image.height)
        if bottom < image.height:
            for row in range(bottom, max(top + 800, bottom - 700), -3):
                line = sample.crop((2, row, sample.width - 2, row + 1))
                background = Image.new("RGB", line.size, "#fffdf8")
                if (
                    not ImageChops.difference(line, background)
                    .point(lambda value: 0 if value < 16 else value)
                    .getbbox()
                ):
                    bottom = row
                    break
        tile = Image.new("RGB", (image.width + 36, bottom - top + 58), "#ece8df")
        tile.paste(image.crop((0, top, image.width, bottom)), (18, 18))
        output.append(tile)
        top = bottom
    result = []
    for index, tile in enumerate(output, 1):
        ImageDraw.Draw(tile).text((20, tile.height - 24), f"{index} / {len(output)}", fill="#253243")
        data = io.BytesIO()
        tile.save(data, "PNG")
        result.append(data.getvalue())
    return result


async def render_cards(plugin, doc, blocks, variant, max_pages):
    pages, truncated = paginate(blocks, max_pages)
    rendered = []
    try:
        async with asyncio.timeout(45):
            for index, page in enumerate(pages, 1):
                html = card(
                    doc, page, index, len(pages), variant, truncated=truncated and index == len(pages)
                )
                key = f"{doc.doc_id}_{hashlib.sha256(html.encode()).hexdigest()[:16]}_p{index}"
                raw = await asyncio.to_thread(plugin.cache.read, "cards", key, "png")
                if not raw:
                    response = await plugin.ctx.render.html2png(
                        html,
                        viewport={"width": 760, "height": 1400},
                        device_scale_factor=1.5,
                        render_timeout_ms=12000,
                        allow_network=False,
                    )
                    raw = base64.b64decode(response["image_base64"], validate=True)
                    if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) > 9_000_000:
                        return []
                    await asyncio.to_thread(plugin.cache.write, "cards", key, "png", raw)
                rendered.extend(await asyncio.to_thread(split_tall, raw))
    except Exception:
        return []
    return rendered
