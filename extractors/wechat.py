from __future__ import annotations

import html
import re
from datetime import UTC, datetime

from ..models import MediaItem
from ..network import MOBILE_USER_AGENT, SourceError
from .base import article, document, soup_for

PROBE = "https://mp.weixin.qq.com/"
_HEAD_IMG_RE = re.compile(r"\bround_head_img\s*[:=]\s*['\"](https?://[^'\"]+)['\"]")
_CT_RE = re.compile(r"\b(?:var\s+)?ct\s*[:=]\s*['\"]?(\d{9,12})['\"]?")
_SHOW_TYPE_RE = re.compile(r"\b(?:var\s+)?item_show_type\s*[:=]\s*['\"]?(\d+)['\"]?")
_PIC_LIST_RE = re.compile(r"picture_page_info_list\s*=\s*(\[[\s\S]*?\])\s*;")
_CDN_URL_RE = re.compile(r"\bcdn_url\s*:\s*['\"](https?://[^'\"]+)['\"]")


def _clean_wechat_url(raw: str) -> str:
    value = raw.replace("\\x26amp;", "&").replace("\\x26", "&").replace("\\/", "/")
    return html.unescape(value).strip()


async def extract(target, network):
    for mobile in (False, True):
        try:
            response = await network.fetch(
                "wechat",
                target.url,
                allowed=lambda host: host == "mp.weixin.qq.com",
                limit=8_000_000,
                headers={"User-Agent": MOBILE_USER_AGENT} if mobile else None,
            )
            return parse_response(target, response)
        except SourceError as exc:
            if mobile or str(exc) not in {"verification_required", "content_unavailable", "upstream_403"}:
                raise


def parse_response(target, response):
    if "/mp/wappoc_appmsgcaptcha" in response.url:
        raise SourceError("verification_required")
    raw_html = response.body.decode("utf-8", "replace")
    if 'id="js_content"' not in raw_html and "当前环境异常" in raw_html[:40000]:
        raise SourceError("verification_required")
    pic_urls: list[str] = []
    pic_block = _PIC_LIST_RE.search(raw_html)
    if pic_block:
        for match in _CDN_URL_RE.findall(pic_block.group(1)):
            cleaned = _clean_wechat_url(match)
            if cleaned.startswith(("http://", "https://")) and cleaned not in pic_urls:
                pic_urls.append(cleaned)
    show_type = _SHOW_TYPE_RE.search(raw_html)
    is_gallery = (show_type is not None and show_type.group(1) == "8") or bool(pic_urls)

    try:
        doc = article(
            target,
            response,
            selectors="#js_content",
            title_selectors="#activity-name",
            author_selectors="#js_name, #js_author_name",
            og=False,
        )
    except SourceError as exc:
        if exc.args and exc.args[0] == "content_unavailable" and is_gallery and pic_urls:
            soup = soup_for(response.body)

            def _meta(name: str) -> str:
                tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
                return str(tag["content"]).strip() if tag and tag.get("content") else ""

            title_node = soup.select_one("#activity-name") or soup.title
            author_node = soup.select_one("#js_name, #js_author_name")
            doc = document(
                target,
                title=_meta("og:title")
                or (title_node.get_text(" ", strip=True) if title_node else "微信贴图"),
                author=author_node.get_text(" ", strip=True) if author_node else "",
                text=_meta("og:description") or _meta("description") or "",
                media=[MediaItem(url) for url in pic_urls[:40]],
                metadata={"partial": False},
            )
        else:
            raise

    avatar_match = _HEAD_IMG_RE.search(raw_html)
    if avatar_match:
        avatar_url = _clean_wechat_url(avatar_match.group(1))
        if avatar_url.startswith(("http://", "https://")):
            doc.metadata["author_avatar"] = avatar_url

    if not doc.published_at:
        ct_match = _CT_RE.search(raw_html)
        if ct_match:
            try:
                doc.published_at = datetime.fromtimestamp(int(ct_match.group(1)), UTC).isoformat()
            except (ValueError, OSError, OverflowError):
                pass

    if is_gallery:
        existing = {item.url for item in doc.media}
        for url in pic_urls[:40]:
            if url not in existing:
                doc.media.append(MediaItem(url))
                existing.add(url)
        doc.metadata["content_kind"] = "gallery"
        doc.metadata["social"] = True
        doc.metadata["wechat_kind"] = "gallery"
    else:
        doc.metadata["content_kind"] = "article"
    return doc
