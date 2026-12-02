import re
from urllib.parse import urlsplit

from ..models import CommentItem
from ..network import SourceError
from .base import _normalize_url, article, soup_for


async def extract(target, network, source, comments=5):
    parts = urlsplit(target.url)
    components = parts.path.strip("/").split("/")
    if (
        len(components) != 2
        or components[0] != "feed"
        or not components[1].isascii()
        or not components[1].isdigit()
    ):
        raise SourceError("unsupported_coolapk_path")
    host = "www.coolapk1s.com" if source == "coolapk1s" else "www.coolapk.com"
    response = await network.fetch(
        "coolapk", f"https://{host}{parts.path}", allowed=lambda value: value == host
    )
    doc = article(
        target,
        response,
        selectors="article, .article-content, .feed-article, .feed-content, main",
        avatar_selectors=".user-avatar img, .avatar img, .feed-author img",
    )
    soup = soup_for(response.body)
    if comments:
        for row in soup.select(".comment-item, .reply-item, [data-comment-id]", limit=comments):
            body = row.select_one(".comment-content, .reply-content, .message")
            if body:
                author = row.select_one(".username, .author, [rel=author]")
                av_img = row.select_one(".avatar img, .user-avatar img")
                av_url = (
                    _normalize_url(
                        av_img.get("data-src") or av_img.get("data-original") or av_img.get("src") or "",
                        response.url,
                    )
                    if av_img
                    else ""
                )
                like_node = row.select_one(".like-count, .likes")
                like_match = re.search(r"\d+", like_node.get_text(" ", strip=True)) if like_node else None
                time_node = row.select_one("time[datetime], .comment-time")
                created_at = ""
                if time_node:
                    created_at = str(time_node.get("datetime") or time_node.get_text(" ", strip=True))[:40]
                doc.comments.append(
                    CommentItem(
                        author.get_text(" ", strip=True) if author else "",
                        body.get_text(" ", strip=True)[:900],
                        likes=int(like_match.group(0)) if like_match else 0,
                        avatar=av_url,
                        created_at=created_at,
                    )
                )
    is_article = bool(soup.select_one(".article-content, .feed-article")) or (
        len(doc.text) >= 600 and len(doc.blocks) >= 4 and doc.title not in {"", "酷安"}
    )
    doc.metadata.update(
        content_kind="article" if is_article else "gallery",
        social=not is_article,
        source=source,
    )
    return doc
