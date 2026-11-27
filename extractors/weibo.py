from __future__ import annotations

from datetime import datetime
from urllib.parse import urlencode, urlsplit

from ..detection import weibo_article_id, weibo_mid
from ..models import MediaItem
from ..network import SourceError
from .base import article, document, plain


async def extract(target, network):
    if article_id := weibo_article_id(target.url):
        page = await network.fetch(
            "weibo",
            "https://weibo.com/ttarticle/p/show?" + urlencode({"id": article_id}),
            allowed=lambda host: host in {"weibo.com", "www.weibo.com"},
        )
        return article(
            target,
            page,
            selectors=".WB_editor_iframe_new, article, .article-content",
            title_selectors=".WB_artical .title, h1",
            author_selectors=".WB_artical .author1, [rel=author], .author",
        )
    identity = weibo_mid(target.url)
    if not identity:
        host = urlsplit(target.url).hostname
        page = await network.fetch("weibo", target.url, allowed=lambda value: value == host)
        return article(target, page, selectors="article, .WB_detail, .article-content, main")
    host = "m.weibo.cn"
    headers = {"Referer": "https://m.weibo.cn/", "Accept": "application/json"}

    async def get(path):
        return (
            await network.fetch(
                "weibo", f"https://{host}{path}", headers=headers, allowed=lambda value: value == host
            )
        ).json()

    result = await get("/statuses/show?" + urlencode({"id": identity}))
    if result.get("ok") != 1 or not isinstance(result.get("data"), dict):
        raise SourceError("content_unavailable")
    row = result["data"]

    async def fields(post, depth=0):
        text = post.get("text") or ""
        if post.get("isLongText") and str(post.get("id") or "").isdigit():
            try:
                long = await get("/statuses/extend?" + urlencode({"id": post["id"]}))
                text = (long.get("data") or {}).get("longTextContent") or text
            except (SourceError, OSError, TimeoutError):
                pass
        text = plain(text)
        author = (post.get("user") or {}).get("screen_name") or ""
        images = []
        for picture in post.get("pics") or []:
            link = (picture.get("large") or {}).get("url") or picture.get("url")
            if link:
                images.append(MediaItem(link))
        nested = post.get("retweeted_status")
        if depth < 2 and isinstance(nested, dict):
            quote_author, quote_text, quote_images = await fields(nested, depth + 1)
            text += f"\n\n转发 · {quote_author}\n{quote_text}"
            images.extend(quote_images)
        return author, text, images

    author, text, images = await fields(row)
    if not text and not images:
        raise SourceError("content_unavailable")
    stamp = row.get("created_at") or ""
    try:
        stamp = datetime.strptime(stamp, "%a %b %d %H:%M:%S %z %Y").isoformat()
    except ValueError:
        pass
    return document(
        target,
        title="微博",
        author=author,
        published_at=stamp,
        text=text,
        media=images,
        metadata={
            "social": True,
            "mid": identity,
            "likes": row.get("attitudes_count"),
            "replies": row.get("comments_count"),
            "retweets": row.get("reposts_count"),
        },
    )
