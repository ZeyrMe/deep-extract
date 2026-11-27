from __future__ import annotations

import base64
from pathlib import Path

from PIL import Image, ImageDraw


def make_grid(paths: list[Path], output: Path, *, columns: int = 3, cell: int = 360) -> Path:
    images = []
    for index, path in enumerate(paths[:9], 1):
        try:
            image = Image.open(path).convert("RGB")
            if image.height > image.width * 3:
                continue
            image.thumbnail((cell - 20, cell - 20))
            canvas = Image.new("RGB", (cell, cell), "white")
            canvas.paste(image, ((cell - image.width) // 2, (cell - image.height) // 2))
            ImageDraw.Draw(canvas).rectangle((0, 0, 52, 32), fill=(20, 20, 20))
            ImageDraw.Draw(canvas).text((12, 7), f"#{index}", fill="white")
            images.append(canvas)
        except (OSError, ValueError):
            continue
    if not images:
        raise ValueError("no_grid_images")
    output.parent.mkdir(parents=True, exist_ok=True)
    grid = Image.new("RGB", (columns * cell, ((len(images) + columns - 1) // columns) * cell), "#eeeeee")
    for index, image in enumerate(images):
        grid.paste(image, ((index % columns) * cell, (index // columns) * cell))
    grid.save(output, format="JPEG", quality=88)
    return output


async def inspect(plugin, path: Path, prompt: str, *, model=""):
    encoded = base64.b64encode(path.read_bytes()).decode()
    result = await plugin.ctx.llm.generate(
        [
            {"role": "system", "content": "只描述图片中可见且与问题有关的内容，不要臆测。"},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}},
                ],
            },
        ],
        model=model,
        max_tokens=1200,
    )
    return str(result.get("response") or "")
