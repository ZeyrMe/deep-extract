from __future__ import annotations

import asyncio
import hashlib
import io
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from .network import SourceError


def image_bytes(raw, maximum):
    try:
        with Image.open(io.BytesIO(raw)) as original:
            if original.width * original.height > 24_000_000:
                raise SourceError("image_dimensions")
            image = ImageOps.exif_transpose(original).convert("RGB")
            image.thumbnail(maximum)
            output = io.BytesIO()
            image.save(output, "JPEG", quality=88)
            return output.getvalue(), image.size
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise SourceError("invalid_image") from exc


class MediaStore:
    def __init__(self, network, cache):
        self.network = network
        self.cache = cache

    async def image(self, platform, url, referer, maximum=(2100, 3000)):
        origin = urlsplit(referer)
        referer = f"{origin.scheme}://{origin.hostname}/" if origin.hostname else ""
        key = hashlib.sha256(f"{url}\n{referer}\n{maximum}".encode()).hexdigest()
        cached = await asyncio.to_thread(self.cache.read, "media", key, "jpg")
        if cached:
            with Image.open(io.BytesIO(cached)) as image:
                return cached, image.size
        body = await self.network.fetch(
            platform, url, limit=8_000_000, headers={"Referer": referer} if referer else None
        )
        data, size = await asyncio.to_thread(image_bytes, body.body, maximum)
        await asyncio.to_thread(self.cache.write, "media", key, "jpg", data)
        return data, size

    async def video(self, platform, url, referer, limit):
        origin = urlsplit(referer)
        key = hashlib.sha256(f"{url}\n{origin.hostname}".encode()).hexdigest()
        cached = await asyncio.to_thread(self.cache.read, "media", key, "mp4")
        if cached and len(cached) <= limit:
            return cached
        headers = {"Referer": f"{origin.scheme}://{origin.hostname}/"} if origin.hostname else None
        body = await self.network.fetch(platform, url, headers=headers, limit=limit)
        if body.body[4:8] != b"ftyp":
            raise SourceError("invalid_video")
        await asyncio.to_thread(self.cache.write, "media", key, "mp4", body.body)
        return body.body
