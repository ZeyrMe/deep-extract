from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

from ..models import CommentItem, MediaItem
from ..network import SourceError
from .base import _normalize_url, article, document, plain, soup_for

_HASHTAG_RE = re.compile(r"#([^#\s]{1,30})#")


def _clean_coolapk_text(raw: str) -> str:
    paragraphs = [plain(line) for line in str(raw or "").splitlines()]
    return "\n\n".join(line for line in paragraphs if line)


def _extract_next_feed(target, response, source: str, comments: int):
    soup = soup_for(response.body)
    node = soup.select_one("#__NEXT_DATA__")
    if not node or not node.string:
        return None
    try:
        data = json.loads(node.string)
    except ValueError:
        return None
    feed = ((data.get("props") or {}).get("pageProps") or {}).get("feed")
    if not isinstance(feed, dict) or not (feed.get("message") or feed.get("picArr")):
        return None

    text = _clean_coolapk_text(feed.get("message") or "")
    title = str(feed.get("message_title") or "").strip() or str(feed.get("title") or "").strip() or "酷安动态"
    author = str(feed.get("username") or "").strip()
    media: list[MediaItem] = []
    seen_urls: set[str] = set()
    for raw_pic in feed.get("picArr") or []:
        url = _normalize_url(raw_pic, response.url)
        if url and url not in seen_urls:
            media.append(MediaItem(url))
            seen_urls.add(url)
    if not media and feed.get("message_cover"):
        cover = _normalize_url(feed["message_cover"], response.url)
        if cover:
            media.append(MediaItem(cover))

    published_at = ""
    if feed.get("dateline"):
        try:
            published_at = datetime.fromtimestamp(float(feed["dateline"]), UTC).isoformat()
        except (TypeError, ValueError, OSError, OverflowError):
            published_at = ""

    is_article = str(feed.get("feedType") or "") in {"feedArticle", "article"}
    metadata: dict = {
        "content_kind": "article" if is_article else "gallery",
        "social": not is_article,
        "source": source,
    }
    if av_url := _normalize_url(feed.get("userAvatar") or "", response.url):
        metadata["author_avatar"] = av_url
    for dst, src_key in (("likes", "likenum"), ("replies", "replynum"), ("favorite", "favnum")):
        if feed.get(src_key) is not None:
            metadata[dst] = feed[src_key]
    if feed.get("ip_location"):
        metadata["ip_location"] = str(feed["ip_location"])
    tags = list(dict.fromkeys(_HASHTAG_RE.findall(text)))[:6]
    if tags:
        metadata["tags"] = tags

    parsed_comments: list[CommentItem] = []
    if comments:
        for row in (feed.get("replyRows") or [])[:comments]:
            if not isinstance(row, dict):
                continue
            body = _clean_coolapk_text(row.get("message") or "")
            if not body:
                continue
            c_time = ""
            if row.get("dateline"):
                try:
                    c_time = datetime.fromtimestamp(float(row["dateline"]), UTC).isoformat()
                except (TypeError, ValueError, OSError, OverflowError):
                    c_time = ""
            parsed_comments.append(
                CommentItem(
                    str(row.get("username") or ""),
                    body[:900],
                    likes=int(row.get("likenum") or 0),
                    avatar=_normalize_url(row.get("userAvatar") or "", response.url),
                    created_at=c_time,
                )
            )

    return document(
        target,
        title=title,
        author=author,
        published_at=published_at,
        text=text or title,
        media=media[:40],
        comments=parsed_comments,
        metadata=metadata,
    )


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
    if next_doc := _extract_next_feed(target, response, source, comments):
        return next_doc

    doc = article(
        target,
        response,
        selectors="article, .article-content, .feed-article, .feed-content, .feed-message, main",
        author_selectors="[rel=author], .author, .userinfo-item a, .username",
        avatar_selectors=".user-avatar img, .avatar img, .feed-author img, .common-userinfo-group img",
    )
    soup = soup_for(response.body)
    like_node = soup.select_one(".feed-like")
    if like_node:
        m_like = re.search(r"\d+", like_node.get_text(" ", strip=True))
        if m_like:
            doc.metadata["likes"] = int(m_like.group(0))
    reply_node = soup.select_one(".feed-reply")
    if reply_node:
        m_rep = re.search(r"\d+", reply_node.get_text(" ", strip=True))
        if m_rep:
            doc.metadata["replies"] = int(m_rep.group(0))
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
