from __future__ import annotations

import hashlib
import re
import time
from datetime import UTC, datetime
from urllib.parse import urlencode, urlsplit

from ..detection import video_aid
from ..models import CommentItem, MediaItem
from ..network import SourceError
from .base import article, document

API = "https://api.bilibili.com"
PROBE = API + "/x/web-interface/view?aid=2"
MIXIN_ORDER = (
    46,
    47,
    18,
    2,
    53,
    8,
    23,
    32,
    15,
    50,
    10,
    31,
    58,
    3,
    45,
    35,
    27,
    43,
    5,
    49,
    33,
    9,
    42,
    19,
    29,
    28,
    14,
    39,
    12,
    38,
    41,
    13,
    37,
    48,
    7,
    16,
    24,
    55,
    40,
    61,
    26,
    17,
    0,
    1,
    60,
    51,
    30,
    4,
    22,
    25,
    54,
    21,
    56,
    59,
    6,
    63,
    57,
    62,
    11,
    36,
    20,
    34,
    44,
    52,
)


def signed_query(keys, **query):
    seed = "".join(
        urlsplit(keys[name]).path.rsplit("/", 1)[-1].split(".", 1)[0] for name in ("img_url", "sub_url")
    )
    if len(seed) != 64:
        raise SourceError("bilibili_signing_unavailable")
    mixed = "".join(seed[position] for position in MIXIN_ORDER[:32])
    ordered = sorted({**query, "wts": int(time.time())}.items())
    digest = hashlib.md5((urlencode(ordered) + mixed).encode(), usedforsecurity=False).hexdigest()
    return dict(ordered, w_rid=digest)


async def mirror(target, network):
    parts = urlsplit(target.url)
    if not parts.path.startswith("/video/"):
        raise SourceError("unsupported_bilibili_mirror_path")
    host = "www.vxbilibili.com"
    response = await network.fetch(
        "bilibili", f"https://{host}{parts.path}", allowed=lambda value: value == host
    )
    return article(target, response, selectors="article, main")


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
            try:
                response = await get("/x/v2/reply", type=1, oid=aid, sort=2, pn=1, ps=max(5, comments))
            except SourceError:
                try:
                    fingerprint = await get("/x/frontend/finger/spi")
                    buvid = fingerprint.get("b_3") or ""
                    if re.fullmatch(r"[A-Za-z0-9-]{8,100}", buvid):
                        headers["Cookie"] = f"buvid3={buvid}"
                except (SourceError, OSError, TimeoutError):
                    pass
                nav = (
                    await network.fetch(
                        "bilibili",
                        f"{API}/x/web-interface/nav",
                        headers=headers,
                        allowed=lambda host: host == "api.bilibili.com",
                    )
                ).json()
                keys = (nav.get("data") or {}).get("wbi_img") or {}
                if not keys:
                    raise SourceError("bilibili_signing_unavailable")
                response = await get(
                    "/x/v2/reply/wbi/main",
                    **signed_query(keys, type=1, oid=aid, mode=3, pagination_str='{"offset":""}'),
                )
            replies = [
                CommentItem(
                    item.get("member", {}).get("uname", ""),
                    item.get("content", {}).get("message", ""),
                    item.get("like", 0),
                )
                for item in (response.get("hot") or response.get("replies") or [])[:comments]
            ]
        except (SourceError, TimeoutError, OSError, ValueError, KeyError):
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
