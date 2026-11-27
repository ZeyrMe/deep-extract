from __future__ import annotations

from urllib.parse import urlsplit

from ..models import CommentItem, ContentBlock, MediaItem
from ..network import SourceError, public_url
from .base import document


def text(value, limit):
    return value[:limit] if isinstance(value, str) else ""


def records(row, key, limit):
    value = row.get(key)
    return [item for item in value[:limit] if isinstance(item, dict)] if isinstance(value, list) else []


def media_url(value):
    address = urlsplit(text(value, 4000))
    if address.hostname and address.scheme in {"http", "https"} and address.username is None:
        return address.geturl()
    return ""


async def extract(target, network, endpoint, token):
    if not endpoint:
        raise SourceError("external_not_configured")
    headers = {"Authorization": f"Bearer {token}"} if token else None
    endpoint_host = urlsplit(endpoint).hostname
    if not endpoint_host or endpoint_host in {"localhost", "127.0.0.1", "::1"}:
        raise SourceError("external_endpoint_denied")
    response = await network.fetch(
        target.platform,
        endpoint,
        method="POST",
        private=True,
        headers=headers,
        payload={
            "schema_version": 1,
            "platform": target.platform,
            "url": public_url(target.url),
            "floor_target": target.floor_target,
        },
    )
    data = response.json()
    if not isinstance(data, dict) or data.get("schema_version") != 1 or data.get("success") is not True:
        raise SourceError("invalid_sidecar_response")
    row = data.get("data")
    if not isinstance(row, dict) or (target.floor_target and row.get("floor_target") != target.floor_target):
        raise SourceError("floor_unavailable")
    media = []
    for item in records(row, "media", 20):
        url = media_url(item.get("url"))
        if url and item.get("kind") in {"image", "video"}:
            media.append(MediaItem(url, item["kind"], text(item.get("alt"), 200)))
    blocks = []
    known_media = {item.url for item in media if item.kind == "image"}
    for item in records(row, "blocks", 200):
        if item.get("kind") == "text":
            blocks.append(ContentBlock("text", text(item.get("text"), 20000)))
        elif item.get("kind") == "image" and item.get("url") in known_media:
            blocks.append(ContentBlock("image", url=item["url"], alt=text(item.get("alt"), 200)))
    comments = (
        [
            CommentItem(text(item.get("author"), 120), text(item.get("text"), 900))
            for item in records(row, "comments", 10)
        ]
        if not target.floor_target
        else []
    )
    body = text(row.get("text"), 200000) or "\n\n".join(block.text for block in blocks if block.text)
    if not body and not media:
        raise SourceError("content_unavailable")
    fields = row.get("metadata")
    metadata = (
        {
            str(key)[:40]: text(value, 300) if isinstance(value, str) else value
            for key, value in list(fields.items())[:30]
            if isinstance(value, (str, int, bool))
        }
        if isinstance(fields, dict)
        else {}
    )
    metadata["source"] = "sidecar"
    return document(
        target,
        title=text(row.get("title"), 400),
        author=text(row.get("author"), 120),
        published_at=text(row.get("published_at"), 60),
        text=body,
        blocks=blocks,
        media=media,
        comments=comments,
        metadata=metadata,
        is_list=row.get("is_list") is True,
    )
