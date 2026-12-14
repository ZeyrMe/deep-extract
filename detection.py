from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

from .network import public_url

URL_RE = re.compile(r"https?://[^\s<>\[\]）)】。，！？；、]+", re.I)
ID_RE = re.compile(r"(?<![A-Za-z0-9_])(?:(?i:BV)[0-9A-Za-z]{10}|(?i:av|cv)[0-9]{2,19})(?![A-Za-z0-9_])")
BV_ALPHABET = "FcwAPNKTMug3GV5Lj7EJnHpWsx4tb8haYeviqBz6rkCy12mUSDQX9RdoZf"
WEIBO_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_GH_LINE_ANCHOR_RE = re.compile(r"^L([0-9]+)(?:-L?([0-9]+))?$", re.I)


def weibo_article_id(url):
    parts = urlsplit(url)
    if parts.hostname == "card.weibo.com":
        match = re.fullmatch(r"/article/m/show/id/(?:1022:)?([0-9]{1,24})", parts.path)
        return match[1] if match else ""
    if parts.path == "/ttarticle/p/show":
        identity = parse_qs(parts.query).get("id", [""])[0]
        return identity if re.fullmatch(r"[0-9]{1,24}", identity) else ""
    return ""


def weibo_mid(url):
    parts = urlsplit(url)
    path = parts.path.strip("/").split("/")
    if len(path) != 2:
        return ""
    owner, value = path
    if owner in {"status", "detail"} and re.fullmatch(r"[0-9]{1,22}", value):
        return value
    if not owner.isascii() or not owner.isdigit() or not re.fullmatch(r"[A-Za-z0-9]{1,16}", value):
        return ""
    groups = []
    while value:
        chunk, value = value[-4:], value[:-4]
        number = 0
        for character in chunk:
            number = number * 62 + WEIBO_ALPHABET.index(character)
        groups.append(str(number).zfill(7) if value else str(number))
    return "".join(reversed(groups))


@dataclass(frozen=True, slots=True)
class LinkTarget:
    platform: str
    url: str
    canonical_url: str
    doc_id: str
    floor_target: str = ""


_MIRROR_HOST_MAP = {
    "twitter.com": "x.com",
    "mobile.twitter.com": "x.com",
    "fixupx.com": "x.com",
    "fixvx.com": "x.com",
    "vxbilibili.com": "www.bilibili.com",
    "fxtwitter.com": "x.com",
    "vxtwitter.com": "x.com",
    "coolapk1s.com": "www.coolapk.com",
    "fxzhihu.com": "www.zhihu.com",
    "zhuanlan.fxzhihu.com": "zhuanlan.zhihu.com",
    "m.bilibili.com": "www.bilibili.com",
    "m.douban.com": "www.douban.com",
}


def _canonicalize_mirror_host(host: str) -> str:
    lowered = host.lower()
    bare = lowered.removeprefix("www.")
    return _MIRROR_HOST_MAP.get(bare, lowered)


def _clean_url(raw: str) -> str:
    value = raw.strip().strip(".,!?;:，。！？；：\"'")
    try:
        parts = urlsplit(value)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return ""
    if (
        parts.scheme not in {"http", "https"}
        or not host
        or parts.username is not None
        or port not in {None, 80, 443}
    ):
        return ""
    if identify_platform(value) == "generic":
        return public_url(urlunsplit(parts._replace(fragment="")))
    canonical_host = _canonicalize_mirror_host(host)
    path = parts.path.rstrip("/") or "/"
    if canonical_host.removeprefix("www.") == "x.com":
        path = re.sub(r"^/i/web/status/", "/i/status/", path)
    query = parse_qsl(parts.query, keep_blank_values=True)
    kept = [
        (key, val) for key, val in query if key.lower() not in {"spm", "from", "share_source", "share_medium"}
    ]
    return urlunsplit((parts.scheme, canonical_host, path, urlencode(kept), parts.fragment))


def domain(host: str, suffix: str) -> bool:
    return host == suffix or host.endswith("." + suffix)


def video_aid(token: str) -> int | None:
    if re.fullmatch(r"(?i:av)[0-9]{1,19}", token):
        return int(token[2:]) or None
    if not re.fullmatch(r"BV1[0-9A-Za-z]{9}", token):
        return None
    digits = list(token)
    digits[3], digits[9] = digits[9], digits[3]
    digits[4], digits[7] = digits[7], digits[4]
    number = 0
    for digit in digits[3:]:
        if digit not in BV_ALPHABET:
            return None
        number = number * 58 + BV_ALPHABET.index(digit)
    return (number & 2251799813685247) ^ 23442827791579


def identify_platform(url: str) -> str:
    host = _canonicalize_mirror_host(urlsplit(url).hostname or "").removeprefix("www.")
    if host in {
        "bilibili.com",
        "m.bilibili.com",
        "t.bilibili.com",
        "b23.tv",
        "bili2233.cn",
        "vxbilibili.com",
    }:
        return "bilibili"
    if host == "github.com":
        return "github"
    if domain(host, "coolapk.com") or domain(host, "coolapk1s.com"):
        return "coolapk"
    if domain(host, "xiaoheihe.cn") or domain(host, "heybox.com"):
        return "xiaoheihe"
    if domain(host, "xiaohongshu.com") or domain(host, "xhslink.com") or host == "xhslink.cn":
        return "xiaohongshu"
    if host in {"weibo.com", "m.weibo.cn", "weibo.cn", "card.weibo.com", "t.cn"}:
        return "weibo"
    if domain(host, "douyin.com") or domain(host, "iesdouyin.com"):
        return "douyin"
    if host == "mp.weixin.qq.com":
        return "wechat"
    if domain(host, "zhihu.com") or domain(host, "fxzhihu.com"):
        return "zhihu"
    if host in {"x.com", "twitter.com", "fxtwitter.com", "vxtwitter.com"}:
        return "x_twitter"
    if any(domain(host, suffix) for suffix in ("nga.cn", "ngabbs.com")):
        return "nga"
    if domain(host, "tieba.baidu.com"):
        return "tieba"
    if domain(host, "douban.com"):
        return "douban"
    return "generic"


def _number(value: str) -> str:
    return value.lstrip("0") or "0"


def content_identity(platform: str, url: str, floor: str = "") -> str:
    """Identify the resource, independently of its transport URL and access credentials."""
    parts = urlsplit(url)
    if platform == "generic":
        return "generic:" + public_url(urlunsplit(parts._replace(fragment="")))
    path = parts.path.rstrip("/")
    query = dict(parse_qsl(parts.query))
    identity = ""
    if platform == "bilibili":
        if match := re.fullmatch(r"/video/([^/]+)", path):
            if aid := video_aid(match[1]):
                part = query.get("p", "1")
                part = (_number(part) or "1") if part.isascii() and part.isdigit() else "1"
                if part == "0":
                    part = "1"
                identity = f"video:{aid}:p{part}"
        elif match := re.fullmatch(r"/read/cv([0-9]+)", path):
            identity = f"article:{_number(match[1])}"
        elif path == "/read/mobile" and query.get("id", "").isascii() and query.get("id", "").isdigit():
            identity = f"article:{_number(query['id'])}"
        elif match := re.fullmatch(r"/(?:opus/)?([0-9]+)", path):
            identity = f"dynamic:{_number(match[1])}"
        elif match := re.fullmatch(r"/bangumi/play/(ep|ss)([0-9]+)", path):
            identity = f"bangumi:{match[1]}:{_number(match[2])}"
    elif platform == "github":
        segments = path.strip("/").split("/")
        if len(segments) >= 2:
            repo = "/".join(segments[:2]).lower()
            route = segments[2:]
            if route == ["pull"]:
                route = ["pulls"]
            identity = "repo:" + repo + ("/" + "/".join(route) if route else "")
            if not floor and route and route[0] == "blob" and len(route) >= 3:
                if anchor := _GH_LINE_ANCHOR_RE.fullmatch(parts.fragment):
                    start = int(anchor[1])
                    end = int(anchor[2]) if anchor[2] else start
                    if start > end:
                        start, end = end, start
                    identity += f"#L{start}" if end == start else f"#L{start}-L{end}"
    elif platform == "x_twitter":
        if match := re.search(r"/status/([0-9]+)(?:/|$)", path):
            identity = f"status:{_number(match[1])}"
    elif platform == "weibo":
        if article_id := weibo_article_id(url):
            identity = f"article:{article_id}"
        elif mid := weibo_mid(url):
            identity = f"status:{mid}"
    elif platform == "wechat":
        if match := re.fullmatch(r"/s/([^/]+)", path):
            identity = f"article:{match[1]}"
        elif (
            path == "/s"
            and query.get("__biz")
            and query.get("mid", "").isascii()
            and query.get("mid", "").isdigit()
            and query.get("idx", "1").isascii()
            and query.get("idx", "1").isdigit()
        ):
            identity = f"article:{query['__biz']}:{_number(query['mid'])}:{_number(query.get('idx') or '1')}"
    elif platform == "coolapk":
        if match := re.fullmatch(r"/feed/([0-9]+)", path):
            identity = f"feed:{_number(match[1])}"
    elif platform == "xiaoheihe":
        if link_id := query.get("link_id"):
            if link_id.isascii() and link_id.isdigit():
                identity = f"post:{_number(link_id)}"
        elif match := re.search(r"/link/([0-9]+)$", path):
            identity = f"post:{_number(match[1])}"
    elif platform == "xiaohongshu":
        if match := re.fullmatch(r"/(?:explore|discovery/item)/([^/]+)", path):
            identity = f"note:{match[1]}"
        elif match := re.fullmatch(r"/user/profile/([^/]+)", path):
            identity = f"profile:{match[1]}"
    elif platform == "douyin":
        if match := re.fullmatch(r"/(?:video|note|share/video|share/note)/([0-9]+)", path):
            identity = f"item:{_number(match[1])}"
        elif query.get("modal_id", "").isascii() and query.get("modal_id", "").isdigit():
            identity = f"item:{_number(query['modal_id'])}"
    elif platform == "zhihu":
        if match := re.search(r"/answer/([0-9]+)$", path):
            identity = f"answer:{_number(match[1])}"
        elif match := re.fullmatch(r"/(question|p|pin)/([0-9]+)", path):
            identity = f"{match[1]}:{_number(match[2])}"
    elif platform == "nga":
        if query.get("tid", "").isascii() and query.get("tid", "").isdigit():
            identity = f"thread:{_number(query['tid'])}"
        elif query.get("pid", "").isascii() and query.get("pid", "").isdigit():
            identity = f"post:{_number(query['pid'])}"
    elif platform == "tieba":
        if match := re.fullmatch(r"/p/([0-9]+)", path):
            identity = f"thread:{_number(match[1])}"
    elif platform == "douban":
        if match := re.fullmatch(r"/(group/topic|subject|review|note)/([0-9]+)", path):
            kind = (parts.hostname or "").split(".")[0] if match[1] == "subject" else "douban"
            identity = f"{kind}:{match[1]}:{_number(match[2])}"
    if not identity:
        # Unresolved short links retain their full non-secret locator until resolution.
        public = urlsplit(public_url(url))
        ignored = {"spm", "from", "share_source", "share_medium", "source", "scene", "feature"}
        query_items = sorted((k, v) for k, v in parse_qsl(public.query) if k.lower() not in ignored)
        identity = urlunsplit(("https", public.netloc, public.path, urlencode(query_items), ""))
    return f"{platform}:{identity}" + (f"#{floor}" if floor else "")


def detect_links(
    text: str,
    *,
    allow_cv: bool = True,
    allow_bare_bv: bool = True,
    allow_bare_av: bool = True,
    allow_floor: bool = True,
    accept: Callable[[LinkTarget], bool] | None = None,
) -> list[LinkTarget]:
    text = (text or "")[:24000]
    found = URL_RE.findall(text)
    for bare in ID_RE.findall(URL_RE.sub(" ", text)):
        token = bare.lower()
        if token.startswith("bv"):
            if allow_bare_bv:
                found.append(f"https://www.bilibili.com/video/BV{bare[2:]}")
        elif token.startswith("av"):
            if allow_bare_av:
                found.append(f"https://www.bilibili.com/video/{token}")
        elif allow_cv:
            found.append(f"https://www.bilibili.com/read/cv{token[2:]}")
    result: list[LinkTarget] = []
    seen: set[str] = set()
    for value in found:
        if not value:
            continue
        canonical = _clean_url(value)
        if not canonical:
            continue
        value = canonical
        parts = urlsplit(canonical)
        fragment = parts.fragment
        floor = (
            fragment
            if allow_floor
            and fragment.startswith(("issuecomment-", "comment-", "reply-", "post-", "pid", "楼"))
            else ""
        )
        platform = identify_platform(canonical)
        if allow_floor and not floor and platform in {"nga", "tieba", "douban", "zhihu"}:
            query = dict(parse_qsl(parts.query))
            comment = query.get("comment_id") or query.get("pid")
            if comment and comment.isascii() and comment.isdigit():
                floor = ("comment-" if "comment_id" in query else "pid") + comment
        if platform in {"nga", "tieba"} and not floor:
            # A thread key identifies the opening post, even when shared from a later page.
            query_items = [(key, val) for key, val in parse_qsl(parts.query) if key not in {"page", "pn"}]
            canonical = urlunsplit(parts._replace(query=urlencode(query_items)))
            value = canonical
        identity = content_identity(platform, canonical, floor)
        if identity in seen:
            continue
        digest = "v2_" + hashlib.sha256(identity.encode()).hexdigest()[:24]
        target = LinkTarget(platform, value, canonical, digest, floor)
        if accept is not None and not accept(target):
            continue
        seen.add(identity)
        result.append(target)
    return result
