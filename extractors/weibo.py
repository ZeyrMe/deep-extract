from __future__ import annotations

from datetime import datetime
from urllib.parse import urlencode, urlsplit

from ..detection import weibo_article_id, weibo_mid
from ..models import MediaItem
from ..network import SourceError
from .base import article, document, plain


async def extract(target, network, *, include_quote=True):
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
        main_text = plain(text)
        text = main_text
        author = (post.get("user") or {}).get("screen_name") or ""
        images = []
        for picture in post.get("pics") or []:
            link = (picture.get("large") or {}).get("url") or picture.get("url")
            if link:
                images.append(MediaItem(link))
        quote_info = None
        nested = post.get("retweeted_status")
        if include_quote and depth < 2 and isinstance(nested, dict):
            quote_author, quote_text, quote_images, _, _ = await fields(nested, depth + 1)
            text += f"\n\n转发 · {quote_author}\n{quote_text}"
            images.extend(quote_images)
            if depth == 0:
                quote_info = {"kind": "转发", "author": quote_author, "text": quote_text}
        return author, text, images, main_text, quote_info

    author, text, images, main_text, quote_info = await fields(row)
    if not text and not images:
        raise SourceError("content_unavailable")
    stamp = row.get("created_at") or ""
    try:
        stamp = datetime.strptime(stamp, "%a %b %d %H:%M:%S %z %Y").isoformat()
    except ValueError:
        pass
    metadata = {
        "social": True,
        "mid": identity,
        "likes": row.get("attitudes_count"),
        "replies": row.get("comments_count"),
        "retweets": row.get("reposts_count"),
    }
    if quote_info:
        metadata["main_text"] = main_text
        metadata["quote"] = quote_info
    return document(
        target,
        title="微博",
        author=author,
        published_at=stamp,
        text=text,
        media=images,
        metadata=metadata,
    )
