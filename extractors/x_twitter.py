from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

from ..models import MediaItem
from ..network import SourceError
from .base import document

PROBE = "/jack/status/20"
STATUS_PATH = re.compile(r"/([A-Za-z0-9_]+)/status/([0-9]+)(?:/(?:photo|video)/[0-9]+)?")


def tweet_fields(row, depth=0, *, include_quote=True):
    author = row.get("author") or row.get("user") or {}
    media = row.get("media") or {}
    if isinstance(media, dict):
        photos = media.get("photos") or []
        videos = media.get("videos") or []
    else:
        photos = videos = []
    images = [MediaItem(item["url"], alt=item.get("altText") or "") for item in photos if item.get("url")]
    duration = None
    for item in videos[:2]:
        if item.get("thumbnail_url"):
            images.append(MediaItem(item["thumbnail_url"]))
        if item.get("url"):
            images.append(MediaItem(item["url"], "video"))
            duration = item.get("duration")
    for item in row.get("media_extended") or []:
        if item.get("thumbnail_url"):
            images.append(MediaItem(item["thumbnail_url"]))
        if item.get("url"):
            images.append(MediaItem(item["url"], "video" if item.get("type") == "video" else "image"))
    main_text = row.get("text") or row.get("full_text") or ""
    text = main_text
    timestamp = row.get("created_timestamp") or row.get("date_epoch")
    translated = row.get("translation") or {}
    metadata = {key: row[key] for key in ("likes", "replies", "retweets", "views", "lang") if key in row}
    metadata["social"] = True
    metadata["content_kind"] = "social_feed"
    if author.get("avatar_url"):
        metadata["author_avatar"] = str(author["avatar_url"])
    if author.get("screen_name"):
        metadata["author_handle"] = str(author["screen_name"])
    if isinstance(translated, dict) and translated.get("text"):
        metadata["translation_zh"] = translated["text"]
    if duration:
        metadata["video_duration"] = duration
    quote = row.get("quote") or row.get("qrt")
    if include_quote and isinstance(quote, dict) and depth < 2:
        nested = tweet_fields(quote, depth + 1, include_quote=include_quote)
        text += f"\n\n引用 · {nested['author']}\n{nested['text']}"
        images.extend(nested["media"])
        if depth == 0:
            metadata["main_text"] = main_text
            quote_payload = {"kind": "引用", "author": nested["author"], "text": nested["text"]}
            nested_handle = nested["metadata"].get("author_handle")
            if nested_handle:
                quote_payload["handle"] = nested_handle
            metadata["quote"] = quote_payload
    return dict(
        title="X 帖子",
        author=author.get("name") or author.get("screen_name") or "",
        text=text,
        media=images[:20],
        metadata=metadata,
        published_at=datetime.fromtimestamp(timestamp, UTC).isoformat()
        if isinstance(timestamp, (int, float))
        else "",
    )


async def extract(target, network, source, *, include_quote=True):
    path = urlsplit(target.url).path
    match = STATUS_PATH.fullmatch(path)
    if not match:
        raise SourceError("unsupported_x_path")
    host = "api.fxtwitter.com" if source == "fxtwitter" else "api.vxtwitter.com"
    suffix = "/zh-cn" if source == "fxtwitter" else ""
    response = await network.fetch(
        "x_twitter",
        f"https://{host}/{match[1]}/status/{match[2]}{suffix}",
        allowed=lambda value: value == host,
    )
    data = response.json()
    row = data.get("tweet") or data
    fields = tweet_fields(row, include_quote=include_quote)
    if not fields["text"] and not fields["media"]:
        raise SourceError("content_unavailable")
    return document(target, **fields)
