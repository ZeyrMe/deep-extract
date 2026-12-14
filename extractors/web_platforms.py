from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from ..models import MediaItem
from ..network import SourceError
from .base import article, document, plain, soup_for


async def fetch_page(target, network, *, source="official"):
    host = urlsplit(target.url).hostname or ""
    url = target.url
    if source == "fxzhihu":
        parts = urlsplit(url)
        host = "zhuanlan.fxzhihu.com" if parts.path.startswith("/p/") else "www.fxzhihu.com"
        url = urlunsplit(("https", host, parts.path, "redirect=false", ""))
    if target.platform == "nga" and (host.endswith("nga.cn") or host.endswith("ngabbs.com")):
        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query))
        query["__output"] = "11"
        url = urlunsplit(parts._replace(query=urlencode(query)))
    return await network.fetch(target.platform, url, allowed=lambda value: value == host)


def nested_dicts(data):
    pending = [data]
    for _ in range(4000):
        if not pending:
            return
        value = pending.pop()
        if isinstance(value, dict):
            yield value
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value[:200])


def initial_json(body, prefix):
    text = body.decode("utf-8", "replace")
    match = re.search(prefix, text)
    if not match:
        return None
    source = text[match.end() :].split("</script>", 1)[0].lstrip()
    source = re.sub(
        r'"(?:\\.|[^"\\])*"|\bundefined\b', lambda part: "null" if part[0] == "undefined" else part[0], source
    )
    try:
        return json.JSONDecoder().raw_decode(source)[0]
    except (ValueError, RecursionError):
        return None


async def xiaohongshu(target, network):
    response = await fetch_page(target, network)
    identity = urlsplit(target.url).path.rsplit("/", 1)[-1]
    data = initial_json(response.body, r"window\.__INITIAL_STATE__\s*=\s*")
    for row in nested_dicts(data):
        if (row.get("noteId") or row.get("id")) != identity or not (row.get("desc") or row.get("imageList")):
            continue
        author = row.get("user") or {}
        media = [
            MediaItem(url)
            for image in row.get("imageList") or []
            if isinstance(image, dict) and (url := image.get("urlDefault") or image.get("urlPre"))
        ]
        info = row.get("interactInfo") or {}
        timestamp = row.get("time")
        metadata = {
            "social": True,
            "content_kind": "video" if row.get("type") == "video" else "gallery",
            "likes": info.get("likedCount"),
            "replies": info.get("commentCount"),
            "favorite": info.get("collectedCount"),
        }
        if info.get("shareCount") is not None:
            metadata["shares"] = info.get("shareCount")
        if author.get("avatar"):
            metadata["author_avatar"] = str(author["avatar"])
        if row.get("ipLocation"):
            metadata["ip_location"] = str(row["ipLocation"])
        tags = [
            str(tag.get("name")).strip()
            for tag in (row.get("tagList") or [])
            if isinstance(tag, dict) and tag.get("name")
        ][:6]
        if tags:
            metadata["tags"] = tags
        return document(
            target,
            title=row.get("title") or "小红书笔记",
            author=author.get("nickname") or "",
            text=row.get("desc") or "",
            media=media,
            published_at=iso(timestamp, divisor=1000),
            metadata=metadata,
        )
    doc = article(target, response, selectors="#detail-desc, .note-scroller, article, main")
    doc.metadata["social"] = True
    doc.metadata["content_kind"] = "gallery"
    return doc


def douyin_id(parts):
    modal = dict(parse_qsl(parts.query)).get("modal_id")
    if modal:
        return modal if modal.isascii() and modal.isdigit() else None
    match = re.fullmatch(r"/(?:share/)?(?:video|note)/([0-9]+)", parts.path)
    return match[1] if match else None


async def douyin(target, network):
    identity = douyin_id(urlsplit(target.url))
    if not identity:
        raise SourceError("unsupported_douyin_path")
    response = await fetch_page(target, network)
    soup = soup_for(response.body)
    for node in soup.select("script#RENDER_DATA, script#SIGI_STATE"):
        try:
            data = json.loads(unquote(node.string or ""))
        except (ValueError, RecursionError):
            continue
        for row in nested_dicts(data):
            item_id = row.get("aweme_id") or row.get("awemeId") or row.get("id")
            if str(item_id) != identity or not (row.get("video") or row.get("images") or row.get("desc")):
                continue
            author = row.get("author") or {}
            video = row.get("video") or {}
            media = []
            for image in row.get("images") or []:
                if url := first_url(image):
                    media.append(MediaItem(url))
            if not media and (url := first_url(video.get("cover") or video.get("dynamicCover"))):
                media.append(MediaItem(url))
            if not row.get("images") and (url := first_url(video.get("play_addr") or video.get("playAddr"))):
                media.append(MediaItem(url, "video"))
            stats = row.get("statistics") or {}

            def count(key, alias):
                value = stats.get(key)
                return stats.get(alias) if value is None else value

            metadata = {
                "social": True,
                "content_kind": "gallery" if row.get("images") else "video",
                "likes": count("digg_count", "diggCount"),
                "replies": count("comment_count", "commentCount"),
            }
            avatar_url = first_url(author.get("avatar_thumb") or author.get("avatarThumb"))
            if avatar_url:
                metadata["author_avatar"] = avatar_url
            collect = count("collect_count", "collectCount")
            if collect is not None:
                metadata["favorite"] = collect
            share = count("share_count", "shareCount")
            if share is not None:
                metadata["shares"] = share
            return document(
                target,
                title="抖音图文" if row.get("images") else "抖音视频",
                author=author.get("nickname") or "",
                text=row.get("desc") or "",
                media=media,
                published_at=iso(row.get("create_time") or row.get("createTime")),
                metadata=metadata,
            )
    doc = article(target, response, selectors="[data-e2e='feed-video-desc'], .video-info, article, main")
    doc.metadata["social"] = True
    doc.metadata["content_kind"] = "video"
    return doc


def first_url(value):
    if isinstance(value, str) and value.startswith(("https://", "http://")):
        return value
    if isinstance(value, dict):
        options = value.get("url_list") or value.get("urlList") or []
        return next(
            (item for item in options if isinstance(item, str) and item.startswith(("https://", "http://"))),
            "",
        )
    if isinstance(value, list):
        return next(
            (item for item in value if isinstance(item, str) and item.startswith(("https://", "http://"))), ""
        )
    return ""


def iso(timestamp, divisor=1):
    try:
        return datetime.fromtimestamp(float(timestamp) / divisor, UTC).isoformat()
    except (ValueError, TypeError, OverflowError, OSError):
        return ""


async def zhihu(target, network, source="official"):
    response = await fetch_page(target, network, source=source)
    doc = article(
        target,
        response,
        selectors=".RichContent-inner, .Post-RichTextContainer, article, main",
        avatar_selectors=".AuthorInfo-avatar, .Avatar, [rel=author] img",
    )
    path = urlsplit(target.url).path
    if "/pin/" in path:
        doc.metadata["content_kind"] = "social_feed"
        doc.metadata["social"] = True
    elif "/p/" in path:
        doc.metadata["content_kind"] = "article"
        doc.metadata["zhihu_kind"] = "column"
    else:
        doc.metadata["content_kind"] = "article"
        doc.metadata["zhihu_kind"] = "answer"
    soup = soup_for(response.body)
    badge = soup.select_one(".AuthorInfo-badgeText")
    if badge:
        bio = badge.get_text(" ", strip=True)[:80]
        if bio:
            doc.metadata["author_bio"] = bio
    return doc


async def nga(target, network):
    response = await fetch_page(target, network)
    host = urlsplit(response.url).hostname or ""
    if host.endswith(("nga.cn", "ngabbs.com")):
        sample = response.body.decode(
            "gb18030" if b"gbk" in response.body[:400].lower() else "utf-8", "replace"
        )
        begin = sample.find("{")
        if begin >= 0:
            try:
                row = json.JSONDecoder().raw_decode(sample[begin:])[0]
            except (ValueError, RecursionError):
                row = {}
            data = row.get("data") or {}
            thread = data.get("__T") or {}
            forum_info = data.get("__F") or {}
            users = data.get("__U") or {}
            replies = data.get("__R") or []
            if isinstance(replies, dict):
                replies = list(replies.values())
            if target.floor_target:
                anchor = target.floor_target.removeprefix("pid").removeprefix("post-").removeprefix("reply-")
                replies = [
                    reply for reply in replies if isinstance(reply, dict) and str(reply.get("pid")) == anchor
                ]
            if replies and isinstance(replies[0], dict):
                post = replies[0]
                text = plain(post.get("content"))
                if text:
                    metadata = {"content_kind": "article"}
                    if isinstance(forum_info, dict) and forum_info.get("name"):
                        metadata["forum_name"] = str(forum_info["name"])
                    if post.get("lou") is not None:
                        metadata["floor"] = str(post["lou"])
                    if thread.get("replies") is not None:
                        metadata["replies"] = thread.get("replies")
                    user_info = (
                        users.get(str(post.get("authorid") or "")) if isinstance(users, dict) else None
                    )
                    if isinstance(user_info, dict):
                        avatar = user_info.get("avatar")
                        if isinstance(avatar, str) and avatar.startswith(("http://", "https://")):
                            metadata["author_avatar"] = avatar
                    return document(
                        target,
                        title=plain(thread.get("subject")) or "NGA 帖子",
                        author=str(post.get("author") or post.get("authorid") or ""),
                        text=text,
                        published_at=iso(post.get("postdate")),
                        metadata=metadata,
                    )
            if target.floor_target:
                raise SourceError("floor_unavailable")
    doc = article(target, response, selectors=".post-content, .d_post_content, .rich-content, article, main")
    doc.metadata["content_kind"] = "article"
    return doc


async def tieba(target, network):
    response = await fetch_page(target, network)
    doc = article(target, response, selectors=".d_post_content, .p_content, article, main")
    doc.metadata["content_kind"] = "article"
    return doc


async def douban(target, network):
    response = await fetch_page(target, network)
    doc = article(target, response, selectors=".rich-content, .topic-content, #link-report, article, main")
    doc.metadata["content_kind"] = "article"
    return doc


forum = nga
