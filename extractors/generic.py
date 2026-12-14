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
    doc = article(target, response, selectors=selectors)
    doc.metadata.setdefault("content_kind", "article")
    return doc


async def xiaoheihe(target, network):
    host = "api.xiaoheihe.cn"
    from urllib.parse import parse_qs, urlencode, urlsplit

    query = parse_qs(urlsplit(target.url).query)
    link_id = (query.get("link_id") or [""])[0]
    if not link_id:
        parts = urlsplit(target.url)
        suffix = parts.path.rsplit("/", 1)[-1]
        if suffix.isascii() and suffix.isdigit() and "/link/" in parts.path:
            link_id = suffix
        else:
            return await extract(target, network, selectors="article, .post-detail, main")
    share_url = "https://api.xiaoheihe.cn/v3/bbs/app/api/web/share?" + urlencode({"link_id": link_id})
    try:
        response = await network.fetch("xiaoheihe", share_url, allowed=lambda value: value == host)
        page = article(target, response, selectors="article, .post-detail, main")
        if not page.metadata.get("partial"):
            return page
    except (SourceError, OSError, TimeoutError):
        page = None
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
    try:
        row = (await network.fetch("xiaoheihe", endpoint, allowed=lambda value: value == host)).json()
    except (SourceError, OSError, TimeoutError):
        if page:
            return page
        raise
    link = (row.get("result") or row).get("link") or {}
    content = link.get("content") or []
    text = "\n\n".join(
        item["text"]
        for item in content
        if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip()
    )
    if not text:
        if page:
            return page
        raise SourceError("content_unavailable")
    from ..models import MediaItem

    media = [
        MediaItem(item.get("url") or item.get("image_url"))
        for item in content
        if isinstance(item, dict) and (item.get("url") or item.get("image_url"))
    ]
    from .base import document

    user = link.get("user") or {}
    avatar_url = user.get("avatar") or user.get("avater") or ""
    metadata = {
        "link_id": link_id,
        "content_kind": "gallery" if media else "article",
    }
    if media:
        metadata["social"] = True
    if avatar_url:
        metadata["author_avatar"] = str(avatar_url)
    if link.get("link_award_num") is not None:
        metadata["likes"] = link.get("link_award_num")
    if link.get("comment_num") is not None:
        metadata["replies"] = link.get("comment_num")
    return document(
        target,
        title=link.get("title") or "小黑盒帖子",
        author=user.get("username", ""),
        text=text,
        media=media[:20],
        metadata=metadata,
    )
