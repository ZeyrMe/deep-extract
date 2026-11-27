from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import urlencode, urlsplit

from ..detection import video_aid
from ..models import CommentItem, MediaItem
from ..network import SourceError
from .base import article, document

API = "https://api.bilibili.com"
PROBE = API + "/x/web-interface/view?aid=2"


async def extract(target, network, comments=5):
    parts = urlsplit(target.url)
    match = re.fullmatch(r"/video/([^/]+)", parts.path)
    if not match:
        response = await network.fetch(
            "bilibili",
            target.url,
            allowed=lambda host: host == "bilibili.com" or host.endswith(".bilibili.com"),
        )
        return article(
            target,
            response,
            selectors=".article-holder, #read-article-holder, .opus-module-content, article, main",
            author_selectors=".up-name, .opus-module-author__name, [rel=author]",
        )
    aid = video_aid(match[1])
    if not aid:
        raise SourceError("invalid_bilibili_id")
    headers = {"Referer": "https://www.bilibili.com/"}

    async def get(path, **query):
        result = (
            await network.fetch(
                "bilibili",
                f"{API}{path}?{urlencode(query)}",
                headers=headers,
                allowed=lambda host: host == "api.bilibili.com",
            )
        ).json()
        if result.get("code") != 0:
            raise SourceError("bilibili_rejected")
        return result.get("data") or {}

    row = await get("/x/web-interface/view", aid=aid)
    if not row.get("title"):
        raise SourceError("content_unavailable")
    replies = []
    if comments:
        try:
            response = await get("/x/v2/reply", type=1, oid=aid, sort=2, pn=1, ps=max(5, comments))
            replies = [
                CommentItem(
                    item.get("member", {}).get("uname", ""),
                    item.get("content", {}).get("message", ""),
                    item.get("like", 0),
                )
                for item in (response.get("hot") or response.get("replies") or [])[:comments]
            ]
        except (SourceError, TimeoutError, OSError):
            pass
    stats = row.get("stat") or {}
    stats.update(aid=aid, bvid=row.get("bvid"), duration=row.get("duration"))
    return document(
        target,
        title=row["title"],
        author=(row.get("owner") or {}).get("name", ""),
        text=row.get("desc") or "",
        published_at=datetime.fromtimestamp(row["pubdate"], UTC).isoformat() if row.get("pubdate") else "",
        media=[MediaItem(row["pic"])] if row.get("pic") else [],
        comments=replies,
        metadata=stats,
    )
