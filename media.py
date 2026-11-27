from __future__ import annotations

import asyncio
import hashlib
import io
import struct
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from .network import SourceError


def mp4_duration(raw):
    def boxes(start, end):
        while start + 8 <= end:
            size, kind = struct.unpack_from(">I4s", raw, start)
            header = 8
            if size == 1 and start + 16 <= end:
                size = struct.unpack_from(">Q", raw, start + 8)[0]
                header = 16
            elif size == 0:
                size = end - start
            if size < header or start + size > end:
                return
            yield kind, start + header, start + size
            start += size

    if raw[4:8] != b"ftyp":
        return None
    for kind, start, end in boxes(0, len(raw)):
        if kind != b"moov":
            continue
        for child, header, finish in boxes(start, end):
            if child != b"mvhd" or header == finish:
                continue
            version = raw[header]
            if version == 0 and header + 20 <= finish:
                scale, ticks = struct.unpack_from(">II", raw, header + 12)
            elif version == 1 and header + 32 <= finish:
                scale, ticks = struct.unpack_from(">IQ", raw, header + 20)
            else:
                continue
            if scale and ticks:
                return ticks / scale
    return None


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

    async def video(self, platform, url, referer, limit, seconds):
        origin = urlsplit(referer)
        key = hashlib.sha256(f"{url}\n{origin.hostname}".encode()).hexdigest()
        cached = await asyncio.to_thread(self.cache.read, "media", key, "mp4")
        headers = {"Referer": f"{origin.scheme}://{origin.hostname}/"} if origin.hostname else None
        raw = (
            cached
            if cached and len(cached) <= limit
            else (await self.network.fetch(platform, url, headers=headers, limit=limit)).body
        )
        duration = await asyncio.to_thread(mp4_duration, raw)
        if duration is None or duration > seconds:
            raise SourceError("video_duration_limit")
        if raw is not cached:
            await asyncio.to_thread(self.cache.write, "media", key, "mp4", raw)
        return raw
