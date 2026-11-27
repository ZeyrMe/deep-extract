from __future__ import annotations

from urllib.parse import urlsplit

from ..network import SourceError
from .base import article


async def extract(target, network, *, platform=None, allowed_hosts=None, selectors="article, main, body"):
    host = urlsplit(target.url).hostname or ""
    allowed_hosts = allowed_hosts or {host}
    response = await network.fetch(
        platform or target.platform,
        target.url,
        allowed=lambda value: (
            value in allowed_hosts or any(value.endswith("." + item) for item in allowed_hosts)
        ),
    )
    return article(target, response, selectors=selectors)


async def xiaoheihe(target, network):
    host = "api.xiaoheihe.cn"
    from urllib.parse import parse_qs, urlencode, urlsplit

    query = parse_qs(urlsplit(target.url).query)
    link_id = (query.get("link_id") or [""])[0]
    if not link_id:
        raise SourceError("missing_link_id")
    endpoint = "https://api.xiaoheihe.cn/bbs/app/api/share/data/?" + urlencode(
        {
            "os_type": "web",
            "app": "heybox",
            "client_type": "mobile",
            "version": "999.0.3",
            "x_client_type": "web",
            "x_os_type": "Mac",
            "x_app": "heybox",
            "heybox_id": "-1",
            "offset": 0,
            "limit": 3,
            "link_id": link_id,
        }
    )
    row = (await network.fetch("xiaoheihe", endpoint, allowed=lambda value: value == host)).json()
    link = (row.get("result") or row).get("link") or {}
    content = link.get("content") or []
    text = "\n\n".join(item.get("text", "") for item in content if isinstance(item, dict))
    if not text:
        raise SourceError("content_unavailable")
    from ..models import MediaItem

    media = [
        MediaItem(item.get("url") or item.get("image_url"))
        for item in content
        if isinstance(item, dict) and (item.get("url") or item.get("image_url"))
    ]
    from .base import document

    return document(
        target,
        title=link.get("title") or "小黑盒帖子",
        author=link.get("user", {}).get("username", ""),
        text=text,
        media=media[:20],
        metadata={"link_id": link_id},
    )
