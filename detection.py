from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

URL_RE = re.compile(r"https?://[^\s<>\[\]）)】。，！？；、]+", re.I)
ID_RE = re.compile(r"(?<![A-Za-z0-9_])(?:(?i:BV)[0-9A-Za-z]{10}|(?i:av|cv)[0-9]{1,19})(?![A-Za-z0-9_])")
BV_ALPHABET = "FcwAPNKTMug3GV5Lj7EJnHpWsx4tb8haYeviqBz6rkCy12mUSDQX9RdoZf"


@dataclass(frozen=True, slots=True)
class LinkTarget:
    platform: str
    url: str
    canonical_url: str
    doc_id: str
    floor_target: str = ""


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
    query = parse_qsl(parts.query, keep_blank_values=True)
    kept = [
        (key, val) for key, val in query if key.lower() not in {"spm", "from", "share_source", "share_medium"}
    ]
    return urlunsplit((parts.scheme, host, parts.path.rstrip("/") or "/", urlencode(kept), parts.fragment))


def domain(host: str, suffix: str) -> bool:
    return host == suffix or host.endswith("." + suffix)


def video_aid(token: str) -> int | None:
    if token[:2].lower() == "av" and token[2:].isascii() and token[2:].isdigit():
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
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    if host in {"bilibili.com", "m.bilibili.com", "t.bilibili.com", "b23.tv"}:
        return "bilibili"
    if host == "github.com":
        return "github"
    if domain(host, "coolapk.com") or domain(host, "coolapk1s.com"):
        return "coolapk"
    if domain(host, "xiaoheihe.cn") or domain(host, "heybox.com"):
        return "xiaoheihe"
    if domain(host, "xiaohongshu.com") or domain(host, "xhslink.com"):
        return "xiaohongshu"
    if host in {"weibo.com", "m.weibo.cn", "t.cn"}:
        return "weibo"
    if domain(host, "douyin.com") or domain(host, "iesdouyin.com"):
        return "douyin"
    if host == "mp.weixin.qq.com":
        return "wechat"
    if domain(host, "zhihu.com") or host == "fxzhihu.com":
        return "zhihu"
    if host in {"x.com", "twitter.com", "fxtwitter.com", "vxtwitter.com"}:
        return "x_twitter"
    if any(domain(host, suffix) for suffix in ("nga.cn", "ngabbs.com", "tieba.baidu.com", "douban.com")):
        return "forum"
    return "generic"


def detect_links(text: str, *, allow_cv: bool = True) -> list[LinkTarget]:
    text = (text or "")[:24000]
    found = [_clean_url(value) for value in URL_RE.findall(text)]
    for bare in ID_RE.findall(URL_RE.sub(" ", text)):
        token = bare.lower()
        if token.startswith("bv"):
            found.append(f"https://www.bilibili.com/video/BV{bare[2:]}")
        elif token.startswith("av"):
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
        parts = urlsplit(canonical)
        fragment = parts.fragment
        floor = (
            fragment
            if fragment.startswith(("issuecomment-", "comment-", "reply-", "post-", "pid", "楼"))
            else ""
        )
        platform = identify_platform(canonical)
        identity = canonical
        if platform == "bilibili" and parts.path.startswith("/video/"):
            aid = video_aid(parts.path.split("/")[2])
            if aid:
                identity = f"video:{aid}"
        elif platform == "github":
            identity = parts.path.lower() + (f"#{floor}" if floor else "")
        if identity in seen:
            continue
        seen.add(identity)
        digest = hashlib.sha256(f"{platform}:{identity}".encode()).hexdigest()[:24]
        result.append(LinkTarget(platform, value, canonical, digest, floor))
    return result
