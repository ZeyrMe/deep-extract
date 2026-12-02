from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

URL_RE = re.compile(r"https?://[^\s<>\[\]）)】。，！？；、]+", re.I)
ID_RE = re.compile(r"(?<![A-Za-z0-9_])(?:(?i:BV)[0-9A-Za-z]{10}|(?i:av|cv)[0-9]{2,19})(?![A-Za-z0-9_])")
BV_ALPHABET = "FcwAPNKTMug3GV5Lj7EJnHpWsx4tb8haYeviqBz6rkCy12mUSDQX9RdoZf"
WEIBO_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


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
    "vxbilibili.com": "www.bilibili.com",
    "fxtwitter.com": "x.com",
    "vxtwitter.com": "x.com",
    "coolapk1s.com": "www.coolapk.com",
    "fxzhihu.com": "www.zhihu.com",
    "zhuanlan.fxzhihu.com": "zhuanlan.zhihu.com",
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
    canonical_host = _canonicalize_mirror_host(host)
    query = parse_qsl(parts.query, keep_blank_values=True)
    kept = [
        (key, val) for key, val in query if key.lower() not in {"spm", "from", "share_source", "share_medium"}
    ]
    return urlunsplit(
        (parts.scheme, canonical_host, parts.path.rstrip("/") or "/", urlencode(kept), parts.fragment)
    )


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
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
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


def detect_links(
    text: str,
    *,
    allow_cv: bool = True,
    allow_bare_bv: bool = True,
    allow_bare_av: bool = True,
    allow_floor: bool = True,
) -> list[LinkTarget]:
    text = (text or "")[:24000]
    found = [_clean_url(value) for value in URL_RE.findall(text)]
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
        identity = canonical
        if platform == "bilibili" and parts.path.startswith("/video/"):
            aid = video_aid(parts.path.split("/")[2])
            if aid:
                p_val = parse_qs(parts.query).get("p", [""])[0]
                part_suffix = (
                    f":p{int(p_val)}" if p_val.isascii() and p_val.isdigit() and int(p_val) > 1 else ""
                )
                identity = f"video:{aid}{part_suffix}"
        elif platform == "github":
            identity = parts.path.lower() + (f"#{floor}" if floor else "")
        elif platform == "weibo" and (article_id := weibo_article_id(canonical)):
            identity = f"article:{article_id}" + (f"#{floor}" if floor else "")
        elif platform == "weibo" and (mid := weibo_mid(canonical)):
            identity = f"status:{mid}"
        elif platform == "x_twitter" and (status := re.search(r"/status/([0-9]+)(?:/|$)", parts.path)):
            identity = f"status:{status[1]}"
        elif platform == "coolapk" and parts.path.startswith("/feed/"):
            identity = parts.path
        if identity in seen:
            continue
        seen.add(identity)
        digest = hashlib.sha256(f"{platform}:{identity}".encode()).hexdigest()[:24]
        result.append(LinkTarget(platform, value, canonical, digest, floor))
    return result
