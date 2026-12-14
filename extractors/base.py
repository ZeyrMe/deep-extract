from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from ..models import ContentBlock, MediaItem, NormalizedDoc
from ..network import SourceError, public_url


def document(target, **fields) -> NormalizedDoc:
    return NormalizedDoc(
        target.doc_id,
        target.platform,
        public_url(target.url),
        public_url(target.canonical_url),
        floor_target=target.floor_target,
        **fields,
    )


def soup_for(body):
    return BeautifulSoup(body, "html.parser")


def plain(value) -> str:
    return soup_for(str(value or "")).get_text(" ", strip=True)


def _normalize_url(raw: str, base_url: str) -> str:
    value = str(raw or "").strip()
    if not value or value.startswith("data:"):
        return ""
    if value.startswith("//"):
        value = "https:" + value
    else:
        value = urljoin(base_url, value)
    return value if value.startswith(("http://", "https://")) else ""


def _table_to_markdown(table_node) -> str:
    rows: list[list[str]] = []
    for tr in table_node.find_all("tr"):
        cells = [
            re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).replace("|", "\\|")
            for cell in tr.find_all(["th", "td"], recursive=False)
        ]
        if not cells:
            cells = [
                re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).replace("|", "\\|")
                for cell in tr.find_all(["th", "td"])
            ]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""
    col_count = max(len(r) for r in rows)
    padded = [(r + [""] * col_count)[:col_count] for r in rows]
    lines = [
        "| " + " | ".join(padded[0]) + " |",
        "| " + " | ".join(["---"] * col_count) + " |",
    ]
    for r in padded[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def blocks_for(element, base_url: str):
    blocks = []
    media = []
    if not element:
        return blocks, media
    for unwanted in element.select("script,style,noscript,iframe,button,svg"):
        if unwanted.parent:
            unwanted.decompose()
    pending = []

    def flush(kind: str = "text"):
        text = re.sub(r"[^\S\n]+", " ", "".join(pending)).strip()
        pending.clear()
        if text:
            blocks.append(ContentBlock(kind, text))

    def visit(node):
        if not isinstance(node, Tag):
            if type(node).__name__ == "NavigableString":
                pending.append(str(node).replace("\n", " "))
            return
        if node.name == "img":
            source = node.get("data-src") or node.get("data-original") or node.get("src")
            url = _normalize_url(source, base_url)
            if url and len(media) < 40:
                flush()
                alt = node.get("alt", "")
                blocks.append(ContentBlock("image", url=url, alt=alt))
                media.append(MediaItem(url, alt=alt))
            return
        if node.name == "br":
            pending.append("\n")
            return
        if node.name == "hr":
            flush()
            blocks.append(ContentBlock("markdown", "---"))
            return
        if node.name == "table":
            flush()
            md_table = _table_to_markdown(node)
            if md_table:
                blocks.append(ContentBlock("markdown", md_table))
            return
        if node.name == "pre":
            flush()
            code_txt = node.get_text("\n", strip=False).strip("\n")
            if code_txt.strip():
                blocks.append(ContentBlock("markdown", f"```\n{code_txt}\n```"))
            return
        if node.name in {"h1", "h2", "h3", "h4", "h5", "h6"} and not node.find("img"):
            flush()
            level = int(node.name[1])
            heading_txt = re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()
            if heading_txt:
                blocks.append(ContentBlock("markdown", f"{'#' * level} {heading_txt}"))
            return
        if node.name == "blockquote" and not node.find("img"):
            flush()
            quote_lines = [
                re.sub(r"\s+", " ", line).strip()
                for line in node.get_text("\n", strip=True).splitlines()
                if line.strip()
            ]
            if quote_lines:
                blocks.append(ContentBlock("markdown", "\n".join(f"> {line}" for line in quote_lines)))
            return
        if node.name in {"ul", "ol"} and not node.find("img") and not node.find("table"):
            flush()
            ordered = node.name == "ol"
            items = []
            for idx, li in enumerate(node.find_all("li", recursive=False), 1):
                item_txt = re.sub(r"\s+", " ", li.get_text(" ", strip=True)).strip()
                if item_txt:
                    prefix = f"{idx}." if ordered else "-"
                    items.append(f"{prefix} {item_txt}")
            if items:
                blocks.append(ContentBlock("markdown", "\n".join(items)))
            return
        if node.name == "figcaption" and not node.find("img"):
            flush()
            cap = re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()
            if cap:
                blocks.append(ContentBlock("markdown", f"*{cap}*"))
            return
        for child in node.children:
            visit(child)
        if node.name in {"p", "li", "div", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "blockquote"}:
            flush()

    visit(element)
    flush()
    return blocks, media


def article(
    target,
    response,
    *,
    selectors="article, main, [role=main]",
    title_selectors="h1",
    author_selectors="[rel=author], .author",
    avatar_selectors=".user-avatar img, .avatar img, [rel=author] img",
    og=True,
):
    sample = response.body[:40000].lower()
    if any(
        marker in sample
        for marker in (
            b"cdn-cgi/challenge-platform",
            b"cf-chl-",
            b"<title>just a moment",
            b"<title>access denied",
        )
    ):
        raise SourceError("verification_required")
    soup = soup_for(response.body)
    if (
        not soup.get_text(" ", strip=True)
        and soup.find("script")
        and not soup.select_one("article, main, #js_content, img, meta[property='og:title']")
    ):
        raise SourceError("javascript_required")

    def meta(*names, scope=soup):
        for name in names:
            tag = scope.find("meta", attrs={"property": name}) or scope.find("meta", attrs={"name": name})
            if tag and tag.get("content"):
                return str(tag["content"]).strip()
        return ""

    scope = soup
    if target.floor_target:
        scope = soup.find(id=target.floor_target)
        if scope is None and (
            match := re.fullmatch(r"(comment-|post-|reply-|pid)([0-9]+)", target.floor_target)
        ):
            attribute = "data-comment-id" if match[1] == "comment-" else "data-pid"
            scope = soup.find(attrs={attribute: match[2]})
        if scope is None:
            raise SourceError("floor_unavailable")
    node = soup.select_one(title_selectors) or soup.title
    title = meta("og:title") or (node.get_text(" ", strip=True) if node else "")
    author_node = scope.select_one(author_selectors)
    author = meta("author", "article:author", scope=scope) or (
        author_node.get_text(" ", strip=True) if author_node else ""
    )
    avatar_url = ""
    if avatar_selectors:
        avatar_node = scope.select_one(avatar_selectors)
        if avatar_node:
            img = avatar_node if avatar_node.name == "img" else avatar_node.select_one("img")
            if img:
                avatar_url = _normalize_url(
                    img.get("data-src") or img.get("data-original") or img.get("src") or "",
                    response.url,
                )
    time = scope.select_one("time[datetime]")
    published = meta("article:published_time", scope=scope) or (str(time["datetime"]) if time else "")
    root = scope.select_one(selectors) or (scope if target.floor_target else None)
    blocks, media = blocks_for(root, response.url)
    text = "\n\n".join(block.text for block in blocks if block.text)
    description = meta("og:description", "description") if og and not target.floor_target else ""
    if not text and not media and not description:
        raise SourceError("content_unavailable")
    if not media and not target.floor_target and meta("og:image"):
        og_img = _normalize_url(meta("og:image"), response.url)
        if og_img:
            media = [MediaItem(og_img)]
    metadata = {"partial": not bool(root)}
    if avatar_url:
        metadata["author_avatar"] = avatar_url
    return document(
        target,
        title=title,
        author=author,
        published_at=published,
        text=text or description,
        blocks=blocks,
        media=media,
        metadata=metadata,
    )


def same_host(url):
    host = urlsplit(url).hostname
    return lambda other: other == host
