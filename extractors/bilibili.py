from __future__ import annotations

import hashlib
import re
import time
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlencode, urlsplit

from ..detection import video_aid
from ..models import CommentItem, MediaItem
from ..network import SourceError
from .base import article, document

API = "https://api.bilibili.com"
PROBE = API + "/x/web-interface/view?aid=2"
WBI_STRIP = re.compile(r"[!'()*]")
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
    cleaned = {key: WBI_STRIP.sub("", str(value)) for key, value in query.items()}
    cleaned["wts"] = str(int(time.time()))
    ordered = sorted(cleaned.items())
    digest = hashlib.md5((urlencode(ordered) + mixed).encode(), usedforsecurity=False).hexdigest()
    return dict(ordered, w_rid=digest)


def format_timestamp(seconds) -> str:
    try:
        total = max(0, int(float(seconds)))
    except (TypeError, ValueError):
        return "00:00"
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def merge_subtitles(entries: list[dict], *, window_seconds: int = 45, max_chars: int = 280) -> str:
    segments = []
    start = None
    buf: list[str] = []
    size = 0
    for item in entries:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        try:
            begin = float(item.get("from", 0))
        except (TypeError, ValueError):
            begin = 0.0
        if start is not None and ((begin - start) >= window_seconds or size >= max_chars):
            segments.append(f"[{format_timestamp(start)}] {' '.join(buf)}")
            start = None
            buf = []
            size = 0
        if start is None:
            start = begin
        buf.append(content)
        size += len(content)
    if buf and start is not None:
        segments.append(f"[{format_timestamp(start)}] {' '.join(buf)}")
    return "\n\n".join(segments)


def _pick_subtitle(subtitles: list[dict]) -> dict | None:
    priority = {"zh-cn": 0, "zh-hans": 0, "ai-zh": 1, "zh": 2, "zh-hant": 3, "zh-tw": 3, "en": 4, "ai-en": 5}

    def score(item):
        lang = str(item.get("lan") or "").lower()
        if lang in priority:
            return priority[lang]
        if lang.startswith("zh"):
            return 2
        if lang.startswith("en"):
            return 5
        return 9

    valid = [item for item in subtitles if isinstance(item, dict) and item.get("subtitle_url")]
    return min(valid, key=score) if valid else None


def _extract_ai_summary(data: dict) -> tuple[str, list[dict[str, str]]]:
    if not isinstance(data, dict) or data.get("code", 0) not in (0, None):
        return "", []
    model = data.get("model_result") or {}
    if not isinstance(model, dict):
        return "", []
    summary = str(model.get("summary") or "").strip()
    outline_rows = []
    for section in model.get("outline") or []:
        if not isinstance(section, dict):
            continue
        sec_title = str(section.get("title") or "").strip()
        parts = section.get("part_outline") or []
        if isinstance(parts, list) and parts:
            for part in parts:
                if not isinstance(part, dict):
                    continue
                content = str(part.get("content") or "").strip()
                if not content:
                    continue
                label = f"{sec_title} · {content}" if sec_title and sec_title not in content else content
                outline_rows.append({"time": format_timestamp(part.get("timestamp", 0)), "text": label})
        elif sec_title:
            outline_rows.append({"time": format_timestamp(section.get("timestamp", 0)), "text": sec_title})
    return summary, outline_rows


async def mirror(target, network):
    parts = urlsplit(target.url)
    if not parts.path.startswith("/video/"):
        raise SourceError("unsupported_bilibili_mirror_path")
    host = "www.vxbilibili.com"
    response = await network.fetch(
        "bilibili", f"https://{host}{parts.path}", allowed=lambda value: value == host
    )
    return article(target, response, selectors="article, main")


def _https_url(raw: str) -> str:
    value = str(raw or "").strip()
    if value.startswith("//"):
        value = "https:" + value
    elif value.startswith("http://"):
        value = "https://" + value[7:]
    return value if value.startswith(("http://", "https://")) else ""


def _reply_item(item: dict) -> CommentItem:
    member = item.get("member") or {}
    ctime = item.get("ctime")
    created_at = ""
    if ctime:
        try:
            created_at = datetime.fromtimestamp(float(ctime), UTC).isoformat()
        except (TypeError, ValueError, OSError, OverflowError):
            created_at = ""
    ip_loc = str((item.get("reply_control") or {}).get("location") or "").removeprefix("IP属地：").strip()
    if (item.get("up_action") or {}).get("like"):
        badge = "UP主赞过"
    else:
        lv = (member.get("level_info") or {}).get("current_level")
        badge = f"LV{lv}" if lv else ""
    return CommentItem(
        member.get("uname", ""),
        (item.get("content") or {}).get("message", ""),
        item.get("like", 0) or 0,
        avatar=_https_url(member.get("avatar") or ""),
        created_at=created_at,
        badge=badge,
        ip_location=ip_loc,
    )


async def extract(target, network, comments=5, *, sessdata="", ai_summary=True, subtitle=True):
    parts = urlsplit(target.url)
    match = re.fullmatch(r"/video/([^/]+)", parts.path)
    if not match:
        response = await network.fetch(
            "bilibili",
            target.url,
            allowed=lambda host: host == "bilibili.com" or host.endswith(".bilibili.com"),
        )
        doc = article(
            target,
            response,
            selectors=".article-holder, #read-article-holder, .opus-module-content, article, main",
            author_selectors=".up-name, .opus-module-author__name, [rel=author]",
            avatar_selectors=".up-face-image, .opus-module-author__avatar img, .bili-avatar-img",
        )
        if parts.hostname == "t.bilibili.com" or "/opus/" in parts.path:
            doc.metadata["content_kind"] = "social_feed"
            doc.metadata["social"] = True
        else:
            doc.metadata["content_kind"] = "article"
        return doc
    aid = video_aid(match[1])
    if not aid:
        raise SourceError("invalid_bilibili_id")
    headers = {"Referer": "https://www.bilibili.com/"}
    cookies = []
    clean_sess = re.sub(r"[\r\n;]", "", sessdata or "").strip()
    if clean_sess:
        cookies.append(f"SESSDATA={clean_sess}")
        headers["Cookie"] = "; ".join(cookies)

    async def get(path, **query):
        result = (
            await network.fetch(
                "bilibili",
                f"{API}{path}?{urlencode(query)}",
                headers=headers,
                allowed=lambda host: host == "api.bilibili.com",
            )
        ).json()
        code = result.get("code")
        if code in (-404, 62002):
            raise SourceError("content_removed")
        if code in (-403, 62004, 62012):
            raise SourceError("content_unavailable")
        if code == -101:
            raise SourceError("login_required")
        if code != 0:
            raise SourceError("bilibili_rejected")
        return result.get("data") or {}

    wbi_keys = None

    async def ensure_wbi():
        nonlocal wbi_keys
        if wbi_keys is not None:
            return wbi_keys
        if not any(item.startswith("buvid3=") for item in cookies):
            try:
                fingerprint = await get("/x/frontend/finger/spi")
                buvid = fingerprint.get("b_3") or ""
                if re.fullmatch(r"[A-Za-z0-9-]{8,100}", buvid):
                    cookies.append(f"buvid3={buvid}")
                    headers["Cookie"] = "; ".join(cookies)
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
        wbi_keys = keys
        return wbi_keys

    row = await get("/x/web-interface/view", aid=aid)
    if not row.get("title"):
        raise SourceError("content_unavailable")

    p_raw = parse_qs(parts.query).get("p", ["1"])[0]
    part_index = int(p_raw) if p_raw.isascii() and p_raw.isdigit() and int(p_raw) >= 1 else 1
    pages = row.get("pages") or []
    selected_page = next(
        (p for p in pages if isinstance(p, dict) and p.get("page") == part_index),
        pages[0] if pages and isinstance(pages[0], dict) else {},
    )
    cid = selected_page.get("cid") or row.get("cid") or 0
    part_title = str(selected_page.get("part") or "").strip()
    bvid = str(row.get("bvid") or "")
    up_mid = (row.get("owner") or {}).get("mid") or 0
    desc = str(row.get("desc") or "").strip()

    transcript_source = "desc_only"
    ai_overview = ""
    ai_outline: list[dict[str, str]] = []
    subtitle_text = ""

    # Tier 1: Official Bilibili AI video summary
    if ai_summary and cid and bvid and up_mid:
        try:
            keys = await ensure_wbi()
            conclusion = await get(
                "/x/web-interface/view/conclusion/get",
                **signed_query(keys, bvid=bvid, cid=cid, up_mid=up_mid, web_location="333.788"),
            )
            ai_overview, ai_outline = _extract_ai_summary(conclusion)
            if ai_overview or ai_outline:
                transcript_source = "bili_ai"
        except (SourceError, OSError, TimeoutError, ValueError, KeyError):
            pass

    # Tier 2: Automatic / CC subtitles
    if transcript_source == "desc_only" and subtitle and cid:
        try:
            keys = await ensure_wbi()
            player = await get("/x/player/wbi/v2", **signed_query(keys, aid=aid, cid=cid))
            sub_list = (player.get("subtitle") or {}).get("subtitles") or []
            chosen = _pick_subtitle(sub_list)
            if chosen:
                sub_url = str(chosen["subtitle_url"])
                if sub_url.startswith("//"):
                    sub_url = "https:" + sub_url
                sub_payload = (
                    await network.fetch(
                        "bilibili",
                        sub_url,
                        allowed=lambda host: (
                            host == "bilibili.com" or host.endswith((".bilibili.com", ".hdslb.com"))
                        ),
                    )
                ).json()
                subtitle_text = merge_subtitles(sub_payload.get("body") or [])
                if subtitle_text:
                    transcript_source = "subtitle"
        except (SourceError, OSError, TimeoutError, ValueError, KeyError):
            pass

    # Comments
    replies = []
    if comments:
        try:
            try:
                response = await get("/x/v2/reply", type=1, oid=aid, sort=2, pn=1, ps=max(5, comments))
            except SourceError:
                keys = await ensure_wbi()
                response = await get(
                    "/x/v2/reply/wbi/main",
                    **signed_query(keys, type=1, oid=aid, mode=3, pagination_str='{"offset":""}'),
                )
            replies = [
                _reply_item(item)
                for item in (response.get("hot") or response.get("replies") or [])[:comments]
                if isinstance(item, dict)
            ]
        except (SourceError, TimeoutError, OSError, ValueError, KeyError):
            pass

    stats = dict(row.get("stat") or {})
    stats.update(
        content_kind="video",
        aid=aid,
        bvid=bvid,
        duration=selected_page.get("duration") or row.get("duration"),
        tname=row.get("tname") or "",
        description=desc,
        transcript_source=transcript_source,
        part_index=part_index,
        part_title=part_title if len(pages) > 1 else "",
        pages_count=len(pages),
    )
    avatar_url = _https_url((row.get("owner") or {}).get("face") or "")
    if avatar_url:
        stats["author_avatar"] = avatar_url

    doc_summary = ""
    if transcript_source == "bili_ai":
        stats["video_ai_summary"] = {"summary": ai_overview, "outline": ai_outline}
        sections = []
        if ai_overview:
            sections.append(f"AI 视频总览\n{ai_overview}")
        if ai_outline:
            sections.append(
                "视频章节要点\n" + "\n".join(f"[{item['time']}] {item['text']}" for item in ai_outline)
            )
        if desc:
            sections.append(f"视频简介\n{desc}")
        full_text = "\n\n".join(sections)
        doc_summary = ai_overview or (ai_outline[0]["text"] if ai_outline else "")
    elif transcript_source == "subtitle":
        parts_text = []
        if desc:
            parts_text.append(f"视频简介\n{desc}")
        parts_text.append(f"视频字幕\n{subtitle_text}")
        full_text = "\n\n".join(parts_text)
    else:
        full_text = desc

    return document(
        target,
        title=row["title"],
        author=(row.get("owner") or {}).get("name", ""),
        summary=doc_summary,
        text=full_text,
        published_at=datetime.fromtimestamp(row["pubdate"], UTC).isoformat() if row.get("pubdate") else "",
        media=[MediaItem(row["pic"])] if row.get("pic") else [],
        comments=replies,
        metadata=stats,
    )
