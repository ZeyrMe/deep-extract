from __future__ import annotations

import asyncio
import base64
import hashlib
import io

from PIL import Image, ImageChops, ImageDraw

from .paginator import paginate
from .templates import card


def _is_uniform_row(line: Image.Image, ref_rgb: tuple[int, int, int]) -> bool:
    background = Image.new("RGB", line.size, ref_rgb)
    return (
        not ImageChops.difference(line, background).point(lambda value: 0 if value < 16 else value).getbbox()
    )


def split_tall(raw, *, max_height: int = 10000):
    with Image.open(io.BytesIO(raw)) as original:
        if original.height <= max_height:
            return [raw]
        image = original.convert("RGB")
    sample = image.resize((max(12, image.width // 12), image.height))
    outer_bg = image.getpixel((4, max(0, image.height - 4)))
    text_fill = "#e6edf3" if sum(outer_bg) < 380 else "#253243"
    step = max(800, max_height - 300)
    output = []
    top = 0
    while top < image.height:
        bottom = min(top + step, image.height)
        if bottom < image.height:
            for row in range(bottom, max(top + 800, bottom - 700), -3):
                line = sample.crop((2, row, sample.width - 2, row + 1))
                ref = line.getpixel((0, 0))
                if _is_uniform_row(line, ref):
                    bottom = row
                    break
        tile = Image.new("RGB", (image.width + 36, bottom - top + 58), outer_bg)
        tile.paste(image.crop((0, top, image.width, bottom)), (18, 18))
        output.append(tile)
        top = bottom
    result = []
    for index, tile in enumerate(output, 1):
        ImageDraw.Draw(tile).text((20, tile.height - 24), f"{index} / {len(output)}", fill=text_fill)
        data = io.BytesIO()
        tile.save(data, "PNG")
        result.append(data.getvalue())
    return result


async def render_cards(
    plugin,
    doc,
    blocks,
    variant,
    max_pages,
    *,
    theme=None,
    single_long: bool = True,
    avatar: bytes = b"",
):
    selected_theme = theme or getattr(
        getattr(getattr(plugin, "config", None), "bot", None), "card_theme", "platform"
    )
    pages, truncated = ([list(blocks)], False) if single_long else paginate(blocks, max_pages)
    rendered = []
    try:
        async with asyncio.timeout(45):
            for index, page in enumerate(pages, 1):
                html = card(
                    doc,
                    page,
                    index,
                    len(pages),
                    variant,
                    truncated=truncated and index == len(pages),
                    theme=selected_theme,
                    avatar=avatar,
                )
                key = f"{doc.doc_id}_v5_{hashlib.sha256(html.encode()).hexdigest()[:16]}_p{index}"
                raw = await asyncio.to_thread(plugin.cache.read, "cards", key, "png")
                if not raw:
                    response = await plugin.ctx.render.html2png(
                        html,
                        viewport={"width": 520, "height": 200},
                        device_scale_factor=2.0,
                        full_page=True,
                        render_timeout_ms=15000,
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
