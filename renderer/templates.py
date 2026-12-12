from __future__ import annotations

import base64
import re
from html import escape
from urllib.parse import urlsplit

from .icons import icon, platform_icon

try:
    from pygments import highlight as _pygments_highlight
    from pygments.formatters import HtmlFormatter as _PygmentsFormatter
    from pygments.lexers import TextLexer as _TextLexer
    from pygments.lexers import get_lexer_by_name as _get_lexer_by_name
    from pygments.lexers import get_lexer_for_filename as _get_lexer_for_filename
    from pygments.util import ClassNotFound as _PygmentsClassNotFound
except ImportError:  # pragma: no cover - optional fallback for minimal environments
    _pygments_highlight = None

LABELS = {
    "bilibili": "哔哩哔哩",
    "github": "GitHub",
    "x_twitter": "X",
    "wechat": "微信公众号",
    "coolapk": "酷安",
    "xiaoheihe": "小黑盒",
    "xiaohongshu": "小红书",
    "weibo": "微博",
    "douyin": "抖音",
    "zhihu": "知乎",
    "nga": "NGA 玩家社区",
    "tieba": "百度贴吧",
    "douban": "豆瓣",
}

SKINS = {
    "bilibili": {
        "accent": "#fb7299",
        "secondary": "#00aeec",
        "page_bg": "#ffffff",
        "band": "#f4f5f7",
        "text": "#18191c",
        "muted": "#61666d",
        "subtle": "#9499a0",
        "soft": "#fff2f6",
        "hairline": "#edf0f3",
    },
    "github": {
        "accent": "#0969da",
        "secondary": "#1f2328",
        "page_bg": "#ffffff",
        "band": "#f6f8fa",
        "text": "#1f2328",
        "muted": "#59636e",
        "subtle": "#818b98",
        "soft": "#ddf4ff",
        "hairline": "#d1d9e0",
    },
    "weibo": {
        "accent": "#ff8200",
        "secondary": "#e6162d",
        "page_bg": "#ffffff",
        "band": "#f5f5f5",
        "text": "#222222",
        "muted": "#6e6e73",
        "subtle": "#939399",
        "soft": "#fff6eb",
        "hairline": "#ededed",
    },
    "x_twitter": {
        "accent": "#1d9bf0",
        "secondary": "#0f1419",
        "page_bg": "#ffffff",
        "band": "#f7f9f9",
        "text": "#0f1419",
        "muted": "#536471",
        "subtle": "#71767b",
        "soft": "#e8f5fd",
        "hairline": "#eff3f4",
    },
    "coolapk": {
        "accent": "#11ab60",
        "secondary": "#0c8549",
        "page_bg": "#ffffff",
        "band": "#f4f6f5",
        "text": "#1b221e",
        "muted": "#5e6a63",
        "subtle": "#8c9690",
        "soft": "#eef9f2",
        "hairline": "#ebefec",
    },
    "xiaoheihe": {
        "accent": "#181b20",
        "secondary": "#4f5560",
        "page_bg": "#ffffff",
        "band": "#f4f5f7",
        "text": "#191c22",
        "muted": "#616770",
        "subtle": "#8f959e",
        "soft": "#f3f4f6",
        "hairline": "#ebedf0",
    },
    "xiaohongshu": {
        "accent": "#ff2442",
        "secondary": "#d81b36",
        "page_bg": "#ffffff",
        "band": "#f7f7f7",
        "text": "#222222",
        "muted": "#666666",
        "subtle": "#999999",
        "soft": "#fff1f3",
        "hairline": "#eeeeee",
    },
    "wechat": {
        "accent": "#07c160",
        "secondary": "#576b95",
        "page_bg": "#ffffff",
        "band": "#f7f7f7",
        "text": "#191919",
        "muted": "#5c6470",
        "subtle": "#8c939d",
        "soft": "#eefbf3",
        "hairline": "#ebebeb",
    },
    "zhihu": {
        "accent": "#056de8",
        "secondary": "#0052b4",
        "page_bg": "#ffffff",
        "band": "#f4f6f9",
        "text": "#121212",
        "muted": "#646464",
        "subtle": "#8590a6",
        "soft": "#eef5ff",
        "hairline": "#ebebeb",
    },
    "douyin": {
        "accent": "#fe2c55",
        "secondary": "#25f4ee",
        "page_bg": "#ffffff",
        "band": "#f5f5f6",
        "text": "#161823",
        "muted": "#60626a",
        "subtle": "#8a8d96",
        "soft": "#fff0f3",
        "hairline": "#ececef",
    },
    "nga": {
        "accent": "#8c6239",
        "secondary": "#593b1f",
        "page_bg": "#fff8e6",
        "band": "#f5ebd2",
        "text": "#2b2116",
        "muted": "#6e5c45",
        "subtle": "#937f64",
        "soft": "#f7edd6",
        "hairline": "#e8dcc0",
    },
    "tieba": {
        "accent": "#2b73f3",
        "secondary": "#1c56bf",
        "page_bg": "#ffffff",
        "band": "#f5f6f8",
        "text": "#1a1f29",
        "muted": "#5f6877",
        "subtle": "#8b93a1",
        "soft": "#eef4ff",
        "hairline": "#eceff3",
    },
    "douban": {
        "accent": "#00b51d",
        "secondary": "#007722",
        "page_bg": "#ffffff",
        "band": "#f5f7f5",
        "text": "#1f261f",
        "muted": "#616b61",
        "subtle": "#8c968c",
        "soft": "#edf9ef",
        "hairline": "#eaeeea",
    },
}

LANG_COLORS = {
    "Python": "#3572A5",
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "Go": "#00ADD8",
    "Rust": "#dea584",
    "Java": "#b07219",
    "C++": "#f34b7d",
    "C": "#555555",
    "C#": "#178600",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "SCSS": "#c6538c",
    "Vue": "#41b883",
    "Shell": "#89e051",
    "Ruby": "#701516",
    "PHP": "#4F5D95",
    "Swift": "#F05138",
    "Kotlin": "#A97BFF",
    "Dart": "#00B4AB",
    "Lua": "#000080",
    "Dockerfile": "#384d54",
    "Jupyter Notebook": "#DA5B0B",
    "Makefile": "#427819",
    "Markdown": "#083fa1",
    "Other": "#8c959f",
}

_TS_LINE_RE = re.compile(r"^\[(\d{1,2}:\d{2}(?::\d{2})?)\]\s*(.+)$")


def resolve_content_kind(doc) -> str:
    explicit = str((doc.metadata or {}).get("content_kind") or "").strip()
    if explicit in {"video", "gallery", "social_feed", "article", "github"}:
        return explicit
    platform = getattr(doc, "platform", "")
    url = str(getattr(doc, "url", "") or "")
    if platform == "github":
        return "github"
    if platform == "bilibili":
        if "/read/cv" in url:
            return "article"
        if "t.bilibili.com" in url or "/opus/" in url or (doc.metadata or {}).get("kind") == "dynamic":
            return "social_feed"
        return "video"
    if platform == "douyin":
        return "video"
    if platform in {"xiaohongshu", "coolapk"}:
        return "gallery"
    if platform == "xiaoheihe":
        return "gallery" if getattr(doc, "media", None) else "article"
    if platform in {"x_twitter", "weibo"}:
        return "social_feed"
    return "article"


def format_duration(seconds) -> str:
    try:
        total = int(float(seconds))
    except (TypeError, ValueError):
        return ""
    if total <= 0:
        return ""
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def _compact_num(value) -> str:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return str(value)
    if n >= 10000:
        return f"{n / 10000:.1f}万".replace(".0万", "万")
    if n >= 1000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return str(n)


def _format_date(raw: str) -> str:
    if not raw:
        return ""
    return raw[:16].replace("T", " ") if len(raw) >= 16 and "T" in raw else raw[:10]


def _inline_md(escaped_text: str) -> str:
    placeholders: list[str] = []

    def stash_code(match):
        placeholders.append(f"<code>{match.group(1)}</code>")
        return f"\x00C{len(placeholders) - 1}\x00"

    text = re.sub(r"`([^`\n]+)`", stash_code, escaped_text)
    text = re.sub(
        r"!\[([^\]]*)\]\((https?://[^)\s]+)\)",
        lambda m: (
            f"<span class='md-img-tag'>[图片: {m.group(1)}]</span>"
            if m.group(1).strip()
            else "<span class='md-img-tag'>[图片]</span>"
        ),
        text,
    )
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"<span class='md-link'>\1</span>", text)
    text = re.sub(r"~~([^~\n]+)~~", r"<del>\1</del>", text)
    text = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"__([^_\n]+)__", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"(?<!\w)_([^_\n]+)_(?!\w)", r"<em>\1</em>", text)
    text = re.sub(r"&lt;br\s*/?&gt;", "<br>", text, flags=re.I)
    text = re.sub(r"&lt;kbd&gt;(.*?)&lt;/kbd&gt;", r"<kbd>\1</kbd>", text, flags=re.I)
    for idx, code_html in enumerate(placeholders):
        text = text.replace(f"\x00C{idx}\x00", code_html)
    return text


def render_markdown(text: str) -> str:
    escaped = escape(text or "")
    out: list[str] = []
    parts = re.split(r"(?:```|~~~)[A-Za-z0-9_+-]*\r?\n([\s\S]*?)(?:```|~~~)", escaped)
    for index, segment in enumerate(parts):
        if index % 2 == 1:
            out.append(f"<pre class='code-block'><code>{segment.strip()}</code></pre>")
            continue
        out.append(_render_md_prose(segment))
    return "".join(out)


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", stripped)]


def _parse_table_sep(line: str) -> list[str] | None:
    if "|" not in line:
        return None
    cells = _split_table_row(line)
    if not cells:
        return None
    aligns: list[str] = []
    for cell in cells:
        if not re.fullmatch(r":?-{2,}:?", cell):
            return None
        if cell.startswith(":") and cell.endswith(":"):
            aligns.append("center")
        elif cell.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def _render_md_prose(text: str) -> str:
    lines = text.splitlines()
    html_parts: list[str] = []
    list_items: list[str] = []
    list_tag: str = ""
    quote_lines: list[str] = []
    para_lines: list[str] = []

    def flush_para():
        if para_lines:
            html_parts.append(f"<p>{_inline_md('<br>'.join(para_lines))}</p>")
            para_lines.clear()

    def flush_list():
        nonlocal list_tag
        if list_items:
            tag = list_tag or "ul"
            html_parts.append(f"<{tag}>{''.join(list_items)}</{tag}>")
            list_items.clear()
        list_tag = ""

    def flush_quote():
        if quote_lines:
            html_parts.append(f"<blockquote>{_inline_md('<br>'.join(quote_lines))}</blockquote>")
            quote_lines.clear()

    idx = 0
    while idx < len(lines):
        stripped = lines[idx].strip()
        if not stripped:
            flush_para()
            flush_list()
            flush_quote()
            idx += 1
            continue

        # GFM Table: header row + alignment separator row
        if "|" in stripped and idx + 1 < len(lines):
            aligns = _parse_table_sep(lines[idx + 1].strip())
            if aligns:
                flush_para()
                flush_list()
                flush_quote()
                headers = _split_table_row(stripped)
                col_count = len(aligns)
                headers = (headers + [""] * col_count)[:col_count]
                th_html = "".join(
                    f"<th style='text-align:{aligns[c]}'>{_inline_md(headers[c])}</th>"
                    for c in range(col_count)
                )
                body_rows: list[str] = []
                idx += 2
                while idx < len(lines):
                    row_line = lines[idx].strip()
                    if not row_line or "|" not in row_line:
                        break
                    cells = (_split_table_row(row_line) + [""] * col_count)[:col_count]
                    tds = "".join(
                        f"<td style='text-align:{aligns[c]}'>{_inline_md(cells[c])}</td>"
                        for c in range(col_count)
                    )
                    body_rows.append(f"<tr>{tds}</tr>")
                    idx += 1
                html_parts.append(
                    "<div class='md-table-wrap'><table class='md-table'>"
                    f"<thead><tr>{th_html}</tr></thead>"
                    f"<tbody>{''.join(body_rows)}</tbody>"
                    "</table></div>"
                )
                continue

        if re.fullmatch(r"(?:-{3,}|\*{3,}|_{3,})", stripped):
            flush_para()
            flush_list()
            flush_quote()
            html_parts.append("<hr class='md-hr'>")
            idx += 1
            continue

        heading = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading:
            flush_para()
            flush_list()
            flush_quote()
            level = min(len(heading.group(1)) + 1, 6)
            html_parts.append(f"<h{level}>{_inline_md(heading.group(2))}</h{level}>")
            idx += 1
            continue

        ul_match = re.match(r"^[-*+]\s+(.+)$", stripped)
        ol_match = re.match(r"^\d+[.)]\s+(.+)$", stripped)
        if ul_match or ol_match:
            flush_para()
            flush_quote()
            desired_tag = "ol" if ol_match else "ul"
            if list_tag and list_tag != desired_tag:
                flush_list()
            list_tag = desired_tag
            item_text = (ol_match or ul_match).group(1)
            task_match = re.match(r"^\[([ xX])\]\s+(.+)$", item_text)
            if task_match:
                checked = task_match.group(1).lower() == "x"
                chk_cls = "md-chk checked" if checked else "md-chk"
                chk_mark = "✓" if checked else ""
                list_items.append(
                    f"<li class='md-task'><span class='{chk_cls}'>{chk_mark}</span>"
                    f"<span>{_inline_md(task_match.group(2))}</span></li>"
                )
            else:
                list_items.append(f"<li>{_inline_md(item_text)}</li>")
            idx += 1
            continue

        if stripped.startswith("&gt;"):
            flush_para()
            flush_list()
            quote_lines.append(stripped[4:].lstrip())
            idx += 1
            continue

        flush_list()
        flush_quote()
        para_lines.append(stripped)
        idx += 1

    flush_para()
    flush_list()
    flush_quote()
    return "".join(html_parts)


def _resolve_skin(platform: str, theme: str) -> dict[str, str]:
    base = dict(SKINS.get(platform, SKINS["github"]))
    if theme == "dark":
        base.update(
            {
                "page_bg": "#0d1117",
                "band": "#161b22",
                "text": "#e6edf3",
                "muted": "#9198a1",
                "subtle": "#6e7681",
                "soft": "#1b222c",
                "hairline": "#262c36",
            }
        )
    elif theme == "light":
        base.update(
            {
                "page_bg": "#ffffff",
                "band": "#f4f5f7",
                "text": "#18191c",
                "muted": "#5e6470",
                "subtle": "#8c93a0",
                "soft": "#f4f6f9",
                "hairline": "#eaecef",
            }
        )
    return base


def _avatar_html(author: str, avatar_bytes: bytes, accent: str, size: int = 36) -> str:
    if avatar_bytes:
        src = base64.b64encode(avatar_bytes).decode("ascii")
        return (
            f"<img class='av-img' style='width:{size}px;height:{size}px' "
            f"src='data:image/jpeg;base64,{src}' alt='avatar'>"
        )
    initial = (author or "?").strip()[:1].upper() or "?"
    font_size = max(12, int(size * 0.44))
    return (
        f"<span class='av-init' style='width:{size}px;height:{size}px;"
        f"font-size:{font_size}px;background:{accent}'>{escape(initial)}</span>"
    )


def _brand_chip(platform: str, label_override: str = "") -> str:
    if platform == "xiaohongshu" and not label_override:
        return "<span class='xhs-wordmark'>小红书</span>"
    if platform == "x_twitter" and not label_override:
        return f"<span class='brand-chip brand-x_twitter'>{platform_icon('x_twitter', 16)}</span>"
    label = label_override or LABELS.get(platform, platform)
    return (
        f"<span class='brand-chip brand-{escape(platform)}'>"
        f"{platform_icon(platform, 16)}<span>{escape(label)}</span></span>"
    )


def _status_pill(doc) -> str:
    meta = doc.metadata or {}
    kind = meta.get("kind", "")
    state = str(meta.get("state") or "").lower()
    number = str(meta.get("number") or "")
    tag = str(meta.get("tag") or "")
    if state == "merged":
        return f"<span class='gh-pill pill-purple'>{icon('git_merge', 12)} Merged</span>"
    if state == "open":
        ic = "git_pull_request" if kind == "pr" else "circle_dot"
        return f"<span class='gh-pill pill-green'>{icon(ic, 12)} Open</span>"
    if state == "closed":
        return f"<span class='gh-pill pill-red'>{icon('check_circle', 12)} Closed</span>"
    if kind == "release" and tag:
        return f"<span class='gh-pill pill-blue'>{icon('tag', 12)} {escape(tag)}</span>"
    if number:
        return f"<span class='gh-pill pill-gray'>#{escape(number)}</span>"
    return ""


def _render_media_grid(block) -> str:
    imgs = list(block.images or ())
    if not imgs:
        return ""
    total = block.total_images or len(imgs)
    count = len(imgs)
    cls = "grid-1" if count == 1 else ("grid-2" if count == 2 else ("grid-4" if count <= 4 else "grid-9"))
    tiles: list[str] = []
    for idx, raw in enumerate(imgs[:9]):
        src = base64.b64encode(raw).decode("ascii")
        extra = ""
        if idx == 8 and total > 9:
            extra = f"<span class='grid-more'>+{total - 9}</span>"
        tiles.append(
            f"<div class='grid-cell'><img src='data:image/jpeg;base64,{src}' alt='media'>{extra}</div>"
        )
    return f"<div class='media-grid {cls}'>{''.join(tiles)}</div>"


def _render_bili_ai(block) -> str:
    lines = [line.strip() for line in (block.text or "").splitlines() if line.strip()]
    overview_parts: list[str] = []
    outline_rows: list[tuple[str, str]] = []
    for line in lines:
        match = _TS_LINE_RE.match(line)
        if match:
            outline_rows.append((match.group(1), match.group(2)))
        else:
            overview_parts.append(line)
    parts: list[str] = []
    if overview_parts:
        parts.append(f"<p class='ai-overview'>{'<br>'.join(escape(p) for p in overview_parts)}</p>")
    if outline_rows:
        rows_html = "".join(
            f"<div class='ai-row'><span class='ai-time'>{escape(ts)}</span>"
            f"<span class='ai-point'>{escape(txt)}</span></div>"
            for ts, txt in outline_rows
        )
        parts.append(f"<div class='ai-outline'>{rows_html}</div>")
    return (
        "<section class='band-section'>"
        f"<div class='sec-head'><span class='bili-ai-mark'>{icon('bili_tv', 17)}</span>"
        f"<span class='sec-title'>{escape(block.title or 'AI 视频总结')}</span>"
        "<span class='sec-sub'>官方 AI 摘要</span></div>"
        f"{''.join(parts)}"
        "</section>"
    )


_COMMENT_AVATAR_PALETTE = ("#6b8cce", "#d4847a", "#6ba693", "#9b85c4", "#c49a6c")


def _comment_items_from_block(block) -> list[dict]:
    if getattr(block, "comments", None):
        return list(block.comments)
    parsed = []
    for entry in (block.text or "").split("\n\n"):
        entry = entry.strip()
        if not entry:
            continue
        if " · " in entry:
            author, body = entry.split(" · ", 1)
            parsed.append({"author": author, "text": body})
        else:
            parsed.append({"author": "", "text": entry})
    return parsed


def _render_comments(block, skin: dict[str, str], total_replies=None) -> str:
    items = _comment_items_from_block(block)
    rows_html: list[str] = []
    for idx, item in enumerate(items):
        author = str(item.get("author") or "热心网友")
        body = str(item.get("text") or "").strip()
        if not body:
            continue
        likes = int(item.get("likes") or 0)
        badge = str(item.get("badge") or "").strip()
        created_at = _format_date(str(item.get("created_at") or ""))
        ip_loc = str(item.get("ip_location") or "").strip()
        av_bytes = item.get("avatar_bytes") or b""
        fallback_tint = _COMMENT_AVATAR_PALETTE[
            (sum(ord(ch) for ch in author) + idx) % len(_COMMENT_AVATAR_PALETTE)
        ]
        av_html = _avatar_html(author, av_bytes, fallback_tint, 28)
        badge_html = ""
        if badge:
            badge_cls = "cmt-badge cmt-badge-accent" if "赞过" in badge else "cmt-badge"
            badge_html = f"<span class='{badge_cls}'>{escape(badge)}</span>"
        likes_html = (
            f"<span class='cmt-likes'>{icon('thumbs_up', 12)}<span>{escape(_compact_num(likes))}</span></span>"
            if likes > 0
            else ""
        )
        meta_parts = [part for part in (created_at, ip_loc) if part]
        meta_html = f"<div class='cmt-meta'>{escape(' · '.join(meta_parts))}</div>" if meta_parts else ""
        rows_html.append(
            "<div class='cmt-row'>"
            f"<div class='cmt-av'>{av_html}</div>"
            "<div class='cmt-main'>"
            f"<div class='cmt-top'><div class='cmt-who'><span class='cmt-author'>{escape(author)}</span>{badge_html}</div>{likes_html}</div>"
            f"<p class='cmt-text'>{escape(body)}</p>"
            f"{meta_html}"
            "</div>"
            "</div>"
        )
    if not rows_html:
        return ""
    count_label = f"<span class='sec-sub'>{_compact_num(total_replies)} 条</span>" if total_replies else ""
    return (
        "<section class='band-section cmt-section'>"
        f"<div class='sec-head'>{icon('message_square', 15)}"
        f"<span class='sec-title'>{escape(block.title or '精选评论')}</span>{count_label}</div>"
        f"<div class='cmt-list'>{''.join(rows_html)}</div>"
        "</section>"
    )


def _highlight_code(
    code: str,
    lang: str,
    filename: str,
    start_line: int,
    highlight_lines: tuple[int, int],
) -> str:
    if _pygments_highlight is not None:
        lexer = None
        if lang:
            try:
                lexer = _get_lexer_by_name(lang, stripnl=False)
            except _PygmentsClassNotFound:
                lexer = None
        if lexer is None and filename:
            try:
                lexer = _get_lexer_for_filename(filename, stripnl=False)
            except _PygmentsClassNotFound:
                lexer = None
        if lexer is None:
            lexer = _TextLexer(stripnl=False)
        rendered = _pygments_highlight(
            code,
            lexer,
            _PygmentsFormatter(nowrap=True, classprefix="tok-"),
        )
        raw_lines = rendered.splitlines()
    else:
        raw_lines = [escape(line) for line in code.splitlines()]
    hl_start, hl_end = highlight_lines
    rows: list[str] = []
    for offset, line_html in enumerate(raw_lines):
        lineno = start_line + offset
        hl_cls = " is-hl" if (hl_start and hl_start <= lineno <= hl_end) else ""
        body_html = line_html if line_html else "&nbsp;"
        rows.append(
            f"<div class='code-line{hl_cls}'>"
            f"<span class='code-ln'>{lineno}</span>"
            f"<span class='code-tx'>{body_html}</span>"
            "</div>"
        )
    return "".join(rows)


def _wrap_fade(html: str, faded: bool) -> str:
    if not faded:
        return html
    return f"<div class='fade-clamp'>{html}<div class='fade-veil'></div></div>"


def _render_block(block, archetype: str, skin: dict[str, str] | None = None) -> str:
    if block.kind == "media_grid":
        return _render_media_grid(block)
    if block.image:
        src = base64.b64encode(block.image).decode("ascii")
        if block.is_hero:
            counter = (
                f"<span class='hero-counter'>{icon('images', 12)} 1 / {block.total_images}</span>"
                if block.total_images > 1
                else ""
            )
            dots = ""
            if block.total_images > 1:
                dot_count = min(block.total_images, 7)
                dots = (
                    "<div class='hero-dots'>"
                    + "".join(
                        f"<span class='dot {'active' if idx == 0 else ''}'></span>"
                        for idx in range(dot_count)
                    )
                    + "</div>"
                )
            return (
                f"<div class='hero-bleed'><img src='data:image/jpeg;base64,{src}' alt='hero'>{counter}</div>"
                f"{dots}"
            )
        if block.duration or archetype == "video":
            dur_badge = (
                f"<span class='vid-badge'>{icon('clock', 12)} {escape(block.duration)}</span>"
                if block.duration
                else ""
            )
            return f"<div class='vid-bleed'><img src='data:image/jpeg;base64,{src}' alt='cover'>{dur_badge}</div>"
        return f"<figure class='inline-fig'><img src='data:image/jpeg;base64,{src}' alt='image'></figure>"

    if block.kind == "bili_ai":
        return _render_bili_ai(block)
    if block.kind == "comments":
        return _render_comments(block, skin or SKINS["github"])
    if block.kind == "summary":
        return (
            "<section class='summary-section'>"
            f"<div class='summary-head'><span class='summary-mark'>{icon('sparkles', 14)}</span>"
            f"<span>{escape(block.title or 'AI 摘要')}</span><span class='summary-tag'>速读</span></div>"
            f"<div class='summary-body md-prose'>{render_markdown(block.text)}</div>"
            "</section>"
        )
    if block.kind == "callout":
        head = (
            f"<div class='sec-head'>{icon('bili_tv', 16)}<span class='sec-title'>{escape(block.title)}</span></div>"
            if block.title
            else ""
        )
        body = "".join(
            f"<p class='prose-p'>{_inline_md(escape(p)).replace(chr(10), '<br>')}</p>"
            for p in block.text.split("\n\n")
            if p.strip()
        )
        return f"<section class='band-section'>{head}{body}</section>"
    if block.kind == "desc":
        return (
            "<section class='desc-section'>"
            "<div class='desc-label'>视频简介</div>"
            f"<p class='desc-text'>{_inline_md(escape(block.text)).replace(chr(10), '<br>')}</p>"
            "</section>"
        )
    if block.kind == "code":
        lines_html = _highlight_code(
            block.text,
            block.lang,
            block.title,
            block.start_line,
            block.highlight_lines,
        )
        clamped = " is-clamped" if block.faded else ""
        fade_html = "<div class='code-fade'></div>" if block.faded else ""
        return f"<section class='code-viewer{clamped}'><div class='code-lines'>{lines_html}</div>{fade_html}</section>"
    if block.kind == "translation":
        body_html = (
            f"<div class='trans-prose md-prose'>{render_markdown(block.text)}</div>"
            if block.as_markdown
            else f"<p class='trans-text'>{_inline_md(escape(block.text)).replace(chr(10), '<br>')}</p>"
        )
        inner = (
            "<div class='trans-section'>"
            f"<div class='trans-head'>{icon('languages', 13)}<span>{escape(block.title or 'AI 翻译')}</span></div>"
            f"{body_html}"
            "</div>"
        )
        return _wrap_fade(inner, block.faded)
    if block.kind == "quote":
        title = f"<div class='quote-author'>{escape(block.title)}</div>" if block.title else ""
        return (
            "<div class='quote-card'>"
            f"{title}<p class='quote-text'>{_inline_md(escape(block.text)).replace(chr(10), '<br>')}</p>"
            "</div>"
        )
    if block.kind == "markdown":
        return _wrap_fade(f"<div class='prose md-prose'>{render_markdown(block.text)}</div>", block.faded)
    paragraphs = [p for p in block.text.split("\n\n") if p.strip()]
    if not paragraphs:
        return ""
    cls = "social-p" if archetype == "social_feed" else ("gallery-p" if archetype == "gallery" else "prose-p")
    para_html = "".join(
        f"<p class='{cls}'>{_inline_md(escape(p)).replace(chr(10), '<br>')}</p>" for p in paragraphs
    )
    return _wrap_fade(para_html, block.faded)


def _render_video_header(doc, avatar: bytes, skin: dict[str, str]) -> str:
    meta = doc.metadata or {}
    author = doc.author or "UP主"
    sub_parts = []
    if meta.get("tname"):
        sub_parts.append(str(meta["tname"]))
    date_str = _format_date(doc.published_at)
    if date_str:
        sub_parts.append(date_str)
    author_row = (
        "<div class='v-author-row'>"
        f"<div class='author-left'>{_avatar_html(author, avatar, skin['accent'], 36)}"
        f"<div class='author-meta'><span class='author-name'>{escape(author)}</span>"
        + (f"<span class='author-sub'>{escape(' · '.join(sub_parts))}</span>" if sub_parts else "")
        + "</div></div>"
        f"{_brand_chip(doc.platform)}"
        "</div>"
    )
    title_html = f"<h1 class='v-title'>{escape(doc.title or '视频详情')}</h1>" if doc.title else ""
    stat_bits = []
    if meta.get("view") is not None:
        stat_bits.append(f"<span class='v-stat'>{icon('play', 12)} {_compact_num(meta['view'])} 播放</span>")
    if meta.get("danmaku") is not None:
        stat_bits.append(
            f"<span class='v-stat'>{icon('danmaku', 12)} {_compact_num(meta['danmaku'])} 弹幕</span>"
        )
    if meta.get("reply") is not None or meta.get("replies") is not None:
        rc = meta.get("reply") if meta.get("reply") is not None else meta.get("replies")
        stat_bits.append(f"<span class='v-stat'>{icon('message_square', 12)} {_compact_num(rc)} 评论</span>")
    if (meta.get("pages_count") or 0) > 1:
        p_txt = f"P{meta.get('part_index', 1)}/{meta['pages_count']}"
        if meta.get("part_title"):
            p_txt += f" · {meta['part_title']}"
        stat_bits.append(f"<span class='v-part'>{escape(p_txt)}</span>")
    sub_line = f"<div class='v-subline'>{''.join(stat_bits)}</div>" if stat_bits else ""

    actions = []
    for key, label, ic in (
        ("like", "点赞", "thumbs_up"),
        ("likes", "点赞", "thumbs_up"),
        ("coin", "投币", "coins"),
        ("favorite", "收藏", "star"),
        ("share", "转发", "share"),
        ("shares", "分享", "share"),
    ):
        val = meta.get(key)
        if val is not None:
            actions.append(
                f"<div class='v-act'>{icon(ic, 19)}"
                f"<span class='v-act-num'>{escape(_compact_num(val) if val else label)}</span></div>"
            )
    act_bar = f"<div class='v-actions'>{''.join(actions[:4])}</div>" if actions else ""
    return f"<header class='v-head'>{author_row}{title_html}{sub_line}{act_bar}</header>"


def _render_gallery_author_and_title(doc, avatar: bytes, skin: dict[str, str]) -> str:
    meta = doc.metadata or {}
    author = doc.author or "作者"
    sub_bits = []
    if meta.get("ip_location"):
        sub_bits.append(f"{icon('map_pin', 11)} {escape(str(meta['ip_location']))}")
    date_str = _format_date(doc.published_at)
    if date_str:
        sub_bits.append(escape(date_str))
    sub_html = f"<span class='author-sub'>{' · '.join(sub_bits)}</span>" if sub_bits else ""
    plat_label = "微信贴图" if doc.platform == "wechat" else ""
    author_row = (
        "<div class='g-author-row'>"
        f"<div class='author-left'>{_avatar_html(author, avatar, skin['accent'], 34)}"
        f"<div class='author-meta'><span class='author-name'>{escape(author)}</span>{sub_html}</div></div>"
        f"{_brand_chip(doc.platform, plat_label)}"
        "</div>"
    )
    title_html = f"<h1 class='g-title'>{escape(doc.title)}</h1>" if doc.title else ""
    return f"<header class='g-head'>{author_row}{title_html}</header>"


def _render_gallery_tags_and_stats(doc) -> str:
    meta = doc.metadata or {}
    parts = []
    tags = meta.get("tags") or []
    if isinstance(tags, list) and tags:
        chips = " ".join(f"<span class='hash-tag'>#{escape(str(t))}</span>" for t in tags[:6] if t)
        if chips:
            parts.append(f"<div class='tag-line'>{chips}</div>")
    stats = []
    for key, ic, label in (
        ("likes", "heart", "赞"),
        ("favorite", "star", "收藏"),
        ("replies", "message_square", "评论"),
        ("shares", "share", "分享"),
    ):
        val = meta.get(key)
        if val is not None:
            stats.append(
                f"<span class='hair-stat'>{icon(ic, 15)} <b>{escape(_compact_num(val))}</b> {label}</span>"
            )
    if stats:
        parts.append(f"<div class='hair-stats'>{''.join(stats)}</div>")
    return "".join(parts)


def _render_social_header(doc, avatar: bytes, skin: dict[str, str]) -> str:
    meta = doc.metadata or {}
    author = doc.author or LABELS.get(doc.platform, "动态")
    sub_parts = []
    if meta.get("author_handle"):
        sub_parts.append(f"@{meta['author_handle']}")
    if meta.get("ip_location"):
        sub_parts.append(str(meta["ip_location"]))
    if meta.get("source_device"):
        sub_parts.append(f"来自 {meta['source_device']}")
    date_str = _format_date(doc.published_at)
    if date_str and not meta.get("author_handle"):
        sub_parts.append(date_str)
    sub_html = f"<span class='author-sub'>{escape(' · '.join(sub_parts))}</span>" if sub_parts else ""
    return (
        "<header class='s-head'>"
        f"<div class='author-left'>{_avatar_html(author, avatar, skin['accent'], 42)}"
        f"<div class='author-meta'><span class='author-name s-name'>{escape(author)}</span>{sub_html}</div></div>"
        f"{_brand_chip(doc.platform)}"
        "</header>"
    )


def _render_social_footer_stats(doc) -> str:
    meta = doc.metadata or {}
    date_str = _format_date(doc.published_at)
    time_line = f"<div class='s-time'>{escape(date_str)}</div>" if date_str else ""
    stats = []
    for key, ic, label in (
        ("replies", "message_square", "回复"),
        ("retweets", "repeat", "转发"),
        ("likes", "heart", "点赞"),
        ("views", "bar_chart", "浏览"),
    ):
        val = meta.get(key)
        if val is not None:
            stats.append(f"<span class='hair-stat'>{icon(ic, 15)} <b>{escape(_compact_num(val))}</b></span>")
    stats_line = f"<div class='hair-stats s-stats'>{''.join(stats)}</div>" if stats else ""
    return f"{time_line}{stats_line}"


def _render_article_header(doc, avatar: bytes, skin: dict[str, str]) -> str:
    meta = doc.metadata or {}
    plat_label = LABELS.get(doc.platform, doc.platform)
    extra = []
    if doc.platform == "zhihu":
        sub = "专栏文章" if meta.get("zhihu_kind") == "column" else "知乎回答"
    elif doc.platform == "bilibili":
        sub = "哔哩哔哩专栏"
    elif doc.platform == "nga" and meta.get("forum_name"):
        sub = str(meta["forum_name"])
    else:
        sub = plat_label
    if meta.get("floor"):
        extra.append(f"#{meta['floor']}楼")
    top_bar = (
        "<div class='a-topbar'>"
        f"{_brand_chip(doc.platform, sub)}"
        + (f"<span class='a-floor'>{escape(' · '.join(extra))}</span>" if extra else "")
        + "</div>"
    )
    title = f"<h1 class='a-title'>{escape(doc.title)}</h1>" if doc.title else ""
    author_bits = []
    if doc.author:
        author_bits.append(f"<span class='a-author'>{escape(doc.author)}</span>")
    if meta.get("author_bio"):
        author_bits.append(f"<span class='a-bio'>{escape(str(meta['author_bio']))}</span>")
    date_str = _format_date(doc.published_at)
    if date_str:
        author_bits.append(f"<span class='a-date'>{escape(date_str)}</span>")
    author_row = (
        "<div class='a-author-row'>"
        f"{_avatar_html(doc.author or plat_label, avatar, skin['accent'], 28)}"
        f"<div class='a-author-text'>{''.join(author_bits)}</div></div>"
        if (doc.author or date_str)
        else ""
    )
    return f"<header class='a-head'>{top_bar}<div class='a-head-inner'>{title}{author_row}</div></header>"


def _render_article_footer_stats(doc) -> str:
    meta = doc.metadata or {}
    stats = []
    for key, ic, label in (
        ("likes", "thumbs_up", "赞同"),
        ("replies", "message_square", "回复"),
        ("favorite", "bookmark", "收藏"),
    ):
        val = meta.get(key)
        if val is not None:
            stats.append(
                f"<span class='hair-stat'>{icon(ic, 14)} <b>{escape(_compact_num(val))}</b> {label}</span>"
            )
    return f"<div class='hair-stats'>{''.join(stats)}</div>" if stats else ""


def _render_github_header(doc, avatar: bytes, skin: dict[str, str]) -> str:
    meta = doc.metadata or {}
    parts = [p for p in urlsplit(doc.url).path.strip("/").split("/") if p]
    repo_slug = "/".join(parts[:2]) if len(parts) >= 2 else (doc.author or "GitHub")
    lang_bars = meta.get("language_bars") or []
    lang_bar_html = ""
    if isinstance(lang_bars, list) and lang_bars:
        segs = "".join(
            f"<span style='width:{item['pct']}%;background:{LANG_COLORS.get(str(item.get('name')), '#8c959f')}'></span>"
            for item in lang_bars
            if isinstance(item, dict) and item.get("pct")
        )
        if segs:
            lang_bar_html = f"<div class='gh-lang-bar'>{segs}</div>"
    top_row = (
        "<div class='gh-top'>"
        f"<div class='author-left'>{_avatar_html(doc.author or repo_slug, avatar, skin['accent'], 24)}"
        f"<span class='gh-slug'>{escape(repo_slug)}</span></div>"
        f"{platform_icon('github', 18)}"
        "</div>"
    )
    num_html = f" <span class='gh-num'>#{escape(str(meta['number']))}</span>" if meta.get("number") else ""
    title = f"<h1 class='gh-title'>{escape(doc.title or repo_slug)}{num_html}</h1>"
    pills = []
    status = _status_pill(doc)
    if status:
        pills.append(status)
    if meta.get("is_floor") or getattr(doc, "floor_target", ""):
        pills.append("<span class='gh-pill pill-gray'>评论楼层</span>")
    for lbl in (meta.get("labels") or [])[:4]:
        pills.append(f"<span class='gh-label'>{escape(str(lbl))}</span>")
    pills_row = f"<div class='gh-pills'>{''.join(pills)}</div>" if pills else ""

    file_bar = ""
    if meta.get("kind") == "file" and meta.get("file_path"):
        file_bits = [f"<span class='gh-file-path'>{escape(str(meta['file_path']))}</span>"]
        if meta.get("file_ref"):
            file_bits.append(f"<span class='gh-label'>{escape(str(meta['file_ref']))}</span>")
        if meta.get("line_count"):
            file_bits.append(f"<span class='gh-file-meta'>{int(meta['line_count'])} 行</span>")
        if meta.get("line_start"):
            ls = int(meta["line_start"])
            le = int(meta.get("line_end") or ls)
            range_txt = f"L{ls}" if le == ls else f"L{ls}-L{le}"
            file_bits.append(f"<span class='gh-pill pill-blue'>{range_txt}</span>")
        file_bar = f"<div class='gh-file-bar'>{''.join(file_bits)}</div>"

    stats = []
    lang = meta.get("language")
    if lang:
        dot_color = LANG_COLORS.get(str(lang), "#6e7781")
        stats.append(
            f"<span class='gh-stat'><span class='lang-dot' style='background:{dot_color}'></span>{escape(str(lang))}</span>"
        )
    for key, ic in (
        ("stars", "star"),
        ("forks", "git_fork"),
        ("license", "scale"),
        ("comments_count", "message_square"),
    ):
        val = meta.get(key)
        if val is not None and val != "":
            label = str(val) if key == "license" else _compact_num(val)
            stats.append(f"<span class='gh-stat'>{icon(ic, 13)} {escape(label)}</span>")
    if meta.get("kind") == "pr" and ("additions" in meta or "deletions" in meta):
        adds = int(meta.get("additions") or 0)
        dels = int(meta.get("deletions") or 0)
        diff_html = f"<span class='gh-diff-add'>+{adds}</span> <span class='gh-diff-del'>-{dels}</span>"
        if meta.get("changed_files") is not None:
            diff_html += f" · {int(meta['changed_files'])} files"
        stats.append(f"<span class='gh-stat'>{diff_html}</span>")
    stats_row = f"<div class='gh-stats'>{''.join(stats)}</div>" if stats else ""

    topics = meta.get("topics") or []
    topics_row = (
        "<div class='gh-topics'>"
        + "".join(f"<span class='gh-topic'>{escape(str(t))}</span>" for t in topics[:5])
        + "</div>"
        if topics
        else ""
    )
    return (
        f"<header class='gh-head'>{lang_bar_html}"
        f"<div class='gh-head-inner'>{top_row}{title}{file_bar}{pills_row}{stats_row}{topics_row}</div></header>"
    )


def card(doc, blocks, number, total, variant, *, truncated=False, theme="platform", avatar: bytes = b""):
    skin = _resolve_skin(doc.platform, theme)
    archetype = resolve_content_kind(doc)
    first_page = number == 1
    domain_text = urlsplit(doc.url).hostname or ""

    if not first_page:
        header_html = (
            "<header class='cont-head'>"
            f"<div class='cont-left'>{platform_icon(doc.platform, 15)}"
            f"<span class='cont-title'>{escape(doc.title or LABELS.get(doc.platform, '深读'))}</span></div>"
            f"<span class='cont-page'>{number} / {total}</span>"
            "</header>"
        )
        body_html = "".join(_render_block(b, archetype, skin) for b in blocks)
        body_wrapped = f"<div class='body-pad'>{body_html}</div>"
    elif archetype == "video":
        hero_blocks = [b for idx, b in enumerate(blocks) if idx == 0 and b.image]
        rest_blocks = blocks[len(hero_blocks) :]
        hero_html = "".join(_render_block(b, archetype, skin) for b in hero_blocks)
        header_html = f"{hero_html}{_render_video_header(doc, avatar, skin)}"
        body_html = "".join(_render_block(b, archetype, skin) for b in rest_blocks)
        body_wrapped = f"<div class='v-body'>{body_html}</div>"
    elif archetype == "gallery":
        hero_blocks = [b for idx, b in enumerate(blocks) if idx == 0 and b.image and b.is_hero]
        rest_blocks = blocks[len(hero_blocks) :]
        hero_html = "".join(_render_block(b, archetype, skin) for b in hero_blocks)
        header_html = f"{hero_html}{_render_gallery_author_and_title(doc, avatar, skin)}"
        prose_blocks = [b for b in rest_blocks if b.kind != "comments"]
        cmt_blocks = [b for b in rest_blocks if b.kind == "comments"]
        prose_html = "".join(_render_block(b, archetype, skin) for b in prose_blocks)
        stats_html = _render_gallery_tags_and_stats(doc)
        cmt_html = "".join(_render_block(b, archetype, skin) for b in cmt_blocks)
        body_wrapped = f"<div class='g-body'>{prose_html}{stats_html}</div>{cmt_html}"
    elif archetype == "social_feed":
        header_html = _render_social_header(doc, avatar, skin)
        prose_blocks = [b for b in blocks if b.kind != "comments"]
        cmt_blocks = [b for b in blocks if b.kind == "comments"]
        prose_html = "".join(_render_block(b, archetype, skin) for b in prose_blocks)
        stats_html = _render_social_footer_stats(doc)
        cmt_html = "".join(_render_block(b, archetype, skin) for b in cmt_blocks)
        body_wrapped = f"<div class='s-body'>{prose_html}{stats_html}</div>{cmt_html}"
    elif archetype == "github":
        header_html = _render_github_header(doc, avatar, skin)
        prose_blocks = [b for b in blocks if b.kind != "comments"]
        cmt_blocks = [b for b in blocks if b.kind == "comments"]
        prose_html = "".join(_render_block(b, archetype, skin) for b in prose_blocks)
        cmt_html = "".join(_render_block(b, archetype, skin) for b in cmt_blocks)
        body_wrapped = f"<div class='gh-body'>{prose_html}</div>{cmt_html}"
    else:
        header_html = _render_article_header(doc, avatar, skin)
        prose_blocks = [b for b in blocks if b.kind != "comments"]
        cmt_blocks = [b for b in blocks if b.kind == "comments"]
        prose_html = "".join(_render_block(b, archetype, skin) for b in prose_blocks)
        stats_html = _render_article_footer_stats(doc)
        cmt_html = "".join(_render_block(b, archetype, skin) for b in cmt_blocks)
        body_wrapped = f"<div class='a-body'>{prose_html}{stats_html}</div>{cmt_html}"

    note = "长文仅展示前段" if truncated else (f"{number}/{total}" if total > 1 else escape(variant))
    src_label = (
        escape(domain_text or "x.com")
        if doc.platform == "x_twitter"
        else escape(LABELS.get(doc.platform, doc.platform))
        + (f" · {escape(domain_text)}" if domain_text else "")
    )
    footer_html = (
        "<footer class='sheet-foot'>"
        f"<span class='foot-src'>{platform_icon(doc.platform, 13)} {src_label}</span>"
        f"<span class='foot-note'>{note}</span>"
        "</footer>"
    )

    css = (
        f":root{{"
        f"--accent:{skin['accent']};--secondary:{skin['secondary']};--page-bg:{skin['page_bg']};"
        f"--band:{skin['band']};--text:{skin['text']};--muted:{skin['muted']};"
        f"--subtle:{skin['subtle']};--soft:{skin['soft']};--hairline:{skin['hairline']};"
        f"--font:-apple-system,BlinkMacSystemFont,'PingFang SC','Hiragino Sans GB','WenQuanYi Zen Hei','Microsoft YaHei',sans-serif;"
        f"}}"
        "*{box-sizing:border-box}"
        "html,body{margin:0;padding:0;width:520px;background:var(--page-bg);color:var(--text);font-family:var(--font);-webkit-font-smoothing:antialiased;line-height:1.65}"
        ".sheet{width:100%;background:var(--page-bg);overflow:hidden}"
        "svg.lucide,svg.plat-svg{display:inline-block;vertical-align:middle;flex-shrink:0}"
        ".brand-chip{display:inline-flex;align-items:center;gap:5px;font-size:12px;font-weight:600;color:var(--muted)}"
        ".xhs-wordmark{display:inline-flex;align-items:center;padding:2px 8px;border-radius:6px;background:#ff2442;color:#ffffff;font-size:11.5px;font-weight:700;letter-spacing:0.3px;line-height:1.35}"
        ".brand-bilibili,.brand-github,.brand-x_twitter{color:var(--accent)}"
        ".author-left{display:flex;align-items:center;gap:10px;min-width:0}"
        ".av-img{border-radius:50%;object-fit:cover;flex-shrink:0;border:1px solid var(--hairline)}"
        ".av-init{border-radius:50%;color:#fff;font-weight:700;display:inline-flex;align-items:center;justify-content:center;flex-shrink:0}"
        ".author-meta{display:flex;flex-direction:column;min-width:0;gap:1px}"
        ".author-name{font-size:13.5px;font-weight:700;color:var(--text);line-height:1.25;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"
        ".author-sub{display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:var(--subtle);line-height:1.25}"
        # Video layout
        ".vid-bleed,.hero-bleed{position:relative;width:100%;background:#111;overflow:hidden}"
        ".vid-bleed img{width:100%;max-height:315px;object-fit:cover;display:block}"
        ".hero-bleed img{width:100%;max-height:540px;object-fit:cover;display:block}"
        ".vid-badge,.hero-counter{position:absolute;right:12px;bottom:10px;display:inline-flex;align-items:center;gap:4px;padding:3px 9px;border-radius:999px;background:rgba(0,0,0,.64);color:#fff;font-size:11.5px;font-weight:600}"
        ".hero-counter{top:12px;bottom:auto}"
        ".hero-dots{display:flex;justify-content:center;align-items:center;gap:5px;padding:9px 0 2px}"
        ".dot{width:5px;height:5px;border-radius:50%;background:var(--hairline)}"
        ".dot.active{width:14px;border-radius:999px;background:var(--accent)}"
        ".v-head{padding:12px 18px 0}"
        ".v-author-row,.g-author-row,.s-head{display:flex;align-items:center;justify-content:space-between;gap:10px}"
        ".v-title{margin:10px 0 6px;font-size:18.5px;font-weight:700;line-height:1.4;color:var(--text)}"
        ".v-subline{display:flex;flex-wrap:wrap;align-items:center;gap:12px;font-size:12px;color:var(--subtle);padding-bottom:12px}"
        ".v-stat{display:inline-flex;align-items:center;gap:4px}"
        ".v-part{padding:1px 7px;border-radius:4px;background:var(--soft);color:var(--accent);font-weight:600;font-size:11.5px}"
        ".v-actions{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;padding:12px 4px 14px;border-top:1px solid var(--hairline)}"
        ".v-act{display:flex;flex-direction:column;align-items:center;gap:4px;color:var(--muted)}"
        ".v-act svg{color:var(--text)}"
        ".v-act-num{font-size:11.5px;font-weight:600;color:var(--muted)}"
        # Band & sections (no nested rounded card boxes)
        ".band-section{border-top:8px solid var(--band);padding:14px 18px}"
        ".sec-head{display:flex;align-items:center;gap:7px;margin-bottom:10px}"
        ".bili-ai-mark{display:inline-flex;color:var(--accent)}"
        ".sec-title{font-size:14px;font-weight:700;color:var(--text)}"
        ".sec-sub{margin-left:auto;font-size:11.5px;color:var(--subtle);font-weight:500}"
        ".ai-overview{margin:0 0 10px;font-size:14.5px;line-height:1.68;color:var(--text)}"
        ".ai-outline{border-top:1px solid var(--hairline)}"
        ".ai-row{display:flex;align-items:flex-start;gap:10px;padding:8px 0;border-bottom:1px solid var(--hairline)}"
        ".ai-row:last-child{border-bottom:none;padding-bottom:2px}"
        ".ai-time{flex-shrink:0;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11.5px;font-weight:700;color:var(--secondary);background:var(--soft);padding:1px 6px;border-radius:4px;margin-top:2px}"
        ".ai-point{font-size:13.5px;line-height:1.55;color:var(--text)}"
        ".desc-section{padding:12px 18px 14px;border-top:1px solid var(--hairline)}"
        ".desc-label{font-size:12px;font-weight:700;color:var(--subtle);margin-bottom:4px}"
        ".desc-text{margin:0;font-size:13.5px;line-height:1.65;color:var(--muted)}"
        ".v-body>.prose-p{padding:0 18px}.v-body>.prose-p:first-child{padding-top:12px;border-top:1px solid var(--hairline)}"
        ".summary-section{margin:0 -18px 14px;padding:12px 18px;background:var(--soft);border-bottom:1px solid var(--hairline)}"
        ".gh-body>.summary-section:first-child,.s-body>.summary-section:first-child{margin-top:-14px}"
        ".a-body>.summary-section:first-child{margin-top:-16px}"
        ".g-body>.summary-section:first-child{margin-top:-4px}"
        ".v-body>.summary-section{margin:0;border-top:8px solid var(--band);border-bottom:1px solid var(--hairline)}"
        ".summary-head{display:flex;align-items:center;gap:6px;font-size:12.5px;font-weight:700;color:var(--accent);margin-bottom:6px}"
        ".summary-mark{display:inline-flex}"
        ".summary-tag{margin-left:auto;font-size:11px;font-weight:500;color:var(--subtle)}"
        ".summary-body p{margin:0;font-size:14px;line-height:1.68;color:var(--text)}"
        ".summary-body p+p{margin-top:6px}"
        # Comments (2-column mobile rows)
        ".cmt-list{border-top:1px solid var(--hairline)}"
        ".cmt-row{display:flex;align-items:flex-start;gap:10px;padding:11px 0;border-bottom:1px solid var(--hairline)}"
        ".cmt-row:last-child{border-bottom:none;padding-bottom:2px}"
        ".cmt-av{flex-shrink:0;padding-top:1px}"
        ".cmt-main{flex:1;min-width:0}"
        ".cmt-top{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:3px}"
        ".cmt-who{display:flex;align-items:center;gap:6px;min-width:0}"
        ".cmt-author{font-size:12.5px;font-weight:700;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"
        ".cmt-badge{flex-shrink:0;padding:1px 6px;border-radius:4px;background:var(--band);color:var(--subtle);font-size:10.5px;font-weight:600}"
        ".cmt-badge-accent{background:var(--soft);color:var(--accent)}"
        ".cmt-likes{flex-shrink:0;display:inline-flex;align-items:center;gap:3px;font-size:11.5px;color:var(--subtle);font-weight:600}"
        ".cmt-text{margin:0;font-size:13.5px;line-height:1.58;color:var(--text);word-break:break-word}"
        ".cmt-meta{margin-top:4px;font-size:11px;color:var(--subtle)}"
        # Gallery layout
        ".g-head{padding:12px 18px 4px}"
        ".g-title{margin:10px 0 4px;font-size:18px;font-weight:700;line-height:1.4;color:var(--text)}"
        ".g-body{padding:4px 18px 14px}"
        ".gallery-p{margin:0 0 10px;font-size:14.5px;line-height:1.75;color:var(--text);word-break:break-word}"
        ".tag-line{margin:8px 0 6px;display:flex;flex-wrap:wrap;gap:8px;font-size:13px;font-weight:600;color:var(--secondary)}"
        # Social feed layout
        ".s-head{padding:16px 18px 10px}"
        ".s-name{font-size:15px}"
        ".s-body{padding:0 18px 14px}"
        ".social-p{margin:0 0 10px;font-size:15.5px;line-height:1.65;color:var(--text);word-break:break-word}"
        ".trans-section{margin:10px 0 0;padding:10px 0 0;border-top:1px solid var(--hairline);background:transparent}"
        ".gh-body>.trans-section:first-child,.a-body>.trans-section:first-child,.g-body>.trans-section:first-child,.s-body>.trans-section:first-child,.summary-section+.trans-section,.summary-section+.fade-clamp .trans-section,.gh-body>.fade-clamp:first-child .trans-section,.a-body>.fade-clamp:first-child .trans-section{margin-top:0;padding-top:0;border-top:none}"
        ".trans-head{display:flex;align-items:center;gap:5px;font-size:11.5px;font-weight:700;color:var(--accent);margin-bottom:5px}"
        ".trans-text{margin:0;font-size:14.5px;line-height:1.72;color:var(--text)}"
        ".trans-prose p{font-size:14px;line-height:1.72;color:var(--text)}"
        ".fade-clamp{position:relative}"
        ".fade-veil{position:absolute;left:0;right:0;bottom:0;height:68px;pointer-events:none;background:linear-gradient(to top,var(--page-bg) 0%,var(--page-bg) 18%,transparent 100%);backdrop-filter:blur(1.2px);-webkit-backdrop-filter:blur(1.2px);mask-image:linear-gradient(to top,#000 0%,#000 45%,transparent 100%);-webkit-mask-image:linear-gradient(to top,#000 0%,#000 45%,transparent 100%)}"
        ".quote-card{margin:10px 0 12px;padding:11px 13px;border:1px solid var(--hairline);border-radius:12px;background:var(--band)}"
        ".quote-author{font-size:12.5px;font-weight:700;color:var(--text);margin-bottom:4px}"
        ".quote-text{margin:0;font-size:13.5px;line-height:1.58;color:var(--muted)}"
        ".media-grid{display:grid;gap:2px;margin:10px 0 12px;border-radius:12px;overflow:hidden;background:var(--hairline)}"
        ".grid-1{grid-template-columns:1fr}.grid-1 img{max-height:380px}"
        ".grid-2{grid-template-columns:1fr 1fr}.grid-2 .grid-cell{height:210px}"
        ".grid-4{grid-template-columns:1fr 1fr}.grid-4 .grid-cell{height:165px}"
        ".grid-9{grid-template-columns:repeat(3,1fr)}.grid-9 .grid-cell{height:145px}"
        ".grid-cell{position:relative;overflow:hidden;background:#111}"
        ".grid-cell img{width:100%;height:100%;object-fit:cover;display:block}"
        ".grid-more{position:absolute;inset:0;background:rgba(0,0,0,.55);color:#fff;font-size:20px;font-weight:700;display:flex;align-items:center;justify-content:center}"
        ".s-time{font-size:12px;color:var(--subtle);margin:4px 0 10px}"
        ".hair-stats{display:flex;flex-wrap:wrap;align-items:center;gap:20px;padding-top:11px;margin-top:8px;border-top:1px solid var(--hairline);color:var(--muted);font-size:12.5px}"
        ".hair-stat{display:inline-flex;align-items:center;gap:5px}"
        ".hair-stat b{color:var(--text);font-weight:700}"
        # Article layout
        ".a-topbar{display:flex;align-items:center;justify-content:space-between;padding:11px 18px;border-bottom:1px solid var(--hairline)}"
        ".a-floor{font-size:12px;font-weight:600;color:var(--subtle)}"
        ".a-head-inner{padding:16px 18px 14px;border-bottom:1px solid var(--hairline)}"
        ".a-title{margin:0 0 12px;font-size:20.5px;font-weight:700;line-height:1.38;color:var(--text);word-break:break-word}"
        ".a-author-row{display:flex;align-items:center;gap:9px}"
        ".a-author-text{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;min-width:0}"
        ".a-author{font-size:13.5px;font-weight:600;color:var(--secondary)}"
        ".a-bio,.a-date{font-size:12px;color:var(--subtle)}"
        ".a-body{padding:16px 18px 18px}"
        ".prose-p{margin:0 0 12px;font-size:15px;line-height:1.82;color:var(--text);word-break:break-word}"
        ".inline-fig{margin:14px 0}.inline-fig img{width:100%;max-height:520px;object-fit:contain;border-radius:6px;display:block;background:var(--band)}"
        # GitHub layout
        ".gh-head{border-bottom:1px solid var(--hairline)}"
        ".gh-lang-bar{display:flex;width:100%;height:6px;gap:1.5px;background:var(--page-bg);overflow:hidden}"
        ".gh-lang-bar span{display:block;height:100%;min-width:2px}"
        ".gh-head-inner{padding:15px 18px 14px}"
        ".gh-top{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}"
        ".gh-slug{font-size:14px;font-weight:600;color:var(--muted)}"
        ".gh-title{margin:0 0 10px;font-size:19px;font-weight:700;line-height:1.35;color:var(--text);word-break:break-word}"
        ".gh-num{font-weight:400;color:var(--subtle)}"
        ".gh-pills,.gh-topics{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-bottom:10px}"
        ".gh-pill{display:inline-flex;align-items:center;gap:4px;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:700}"
        ".pill-green{background:#dafbe1;color:#1a7f37}"
        ".pill-purple{background:#fbefff;color:#8250df}"
        ".pill-red{background:#ffebe9;color:#cf222e}"
        ".pill-blue{background:#ddf4ff;color:#0969da}"
        ".pill-gray{background:var(--band);color:var(--muted)}"
        ".gh-label{padding:2px 8px;border-radius:999px;border:1px solid var(--hairline);font-size:11.5px;font-weight:600;color:var(--muted)}"
        ".gh-stats{display:flex;flex-wrap:wrap;align-items:center;gap:14px;font-size:12.5px;color:var(--muted);margin-bottom:6px}"
        ".gh-stat{display:inline-flex;align-items:center;gap:4px;font-weight:500}"
        ".lang-dot{width:9px;height:9px;border-radius:50%;display:inline-block}"
        ".gh-topic{padding:2px 9px;border-radius:999px;background:var(--soft);color:var(--accent);font-size:11.5px;font-weight:600}"
        ".gh-body{padding:14px 18px 18px}"
        ".md-prose h2,.md-prose h3,.md-prose h4,.md-prose h5,.md-prose h6{margin:12px 0 6px;color:var(--text);line-height:1.35}"
        ".md-prose h2{font-size:16.5px;padding-bottom:4px;border-bottom:1px solid var(--hairline)}.md-prose h3{font-size:15px}.md-prose h4,.md-prose h5,.md-prose h6{font-size:14px}"
        ".md-prose p{margin:0 0 10px;font-size:14px;line-height:1.72;color:var(--text)}"
        ".md-prose ul,.md-prose ol{margin:6px 0 10px;padding-left:20px}.md-prose li{margin:4px 0;font-size:14px;line-height:1.65}"
        ".md-prose blockquote{margin:8px 0;padding:4px 12px;border-left:3px solid var(--hairline);border-radius:0;color:var(--muted)}"
        ".md-prose code{padding:1px 5px;border-radius:4px;background:var(--band);font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12.5px}"
        ".md-prose del{color:var(--subtle);text-decoration:line-through}"
        ".md-prose kbd{padding:1px 5px;border-radius:4px;border:1px solid var(--hairline);background:var(--band);font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11.5px}"
        ".md-hr{border:none;border-top:1px solid var(--hairline);margin:14px 0}"
        ".md-img-tag{display:inline-block;padding:1px 6px;border-radius:4px;background:var(--band);color:var(--muted);font-size:12px}"
        ".md-task{list-style:none;margin-left:-18px;display:flex;align-items:flex-start;gap:7px}"
        ".md-chk{display:inline-flex;align-items:center;justify-content:center;width:14px;height:14px;margin-top:4px;border-radius:3px;border:1.5px solid var(--subtle);font-size:10px;font-weight:700;line-height:1;flex-shrink:0}"
        ".md-chk.checked{background:var(--accent);border-color:var(--accent);color:#fff}"
        ".md-table-wrap{margin:10px 0;border:1px solid var(--hairline);border-radius:8px;overflow:hidden}"
        ".md-table{width:100%;border-collapse:collapse;font-size:12.5px;line-height:1.5}"
        ".md-table th,.md-table td{padding:7px 9px;border-bottom:1px solid var(--hairline);border-right:1px solid var(--hairline);word-break:break-word;vertical-align:top}"
        ".md-table th:last-child,.md-table td:last-child{border-right:none}"
        ".md-table tr:last-child td{border-bottom:none}"
        ".md-table th{background:var(--band);font-weight:700;color:var(--text)}"
        ".code-block{margin:10px 0;padding:11px 13px;border-radius:8px;background:var(--band);border:1px solid var(--hairline);overflow:hidden}"
        ".code-block code{background:transparent;padding:0;font-size:12px;line-height:1.55;white-space:pre-wrap;word-break:break-word}"
        ".gh-file-bar{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-bottom:10px}"
        ".gh-file-path{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;color:var(--muted);background:var(--band);padding:2px 8px;border-radius:6px;border:1px solid var(--hairline);word-break:break-all}"
        ".gh-file-meta{font-size:11.5px;color:var(--subtle);font-weight:600}"
        ".gh-diff-add{color:#1a7f37;font-weight:700}"
        ".gh-diff-del{color:#cf222e;font-weight:700}"
        ".code-viewer{position:relative;margin:4px 0 6px;border:1px solid var(--hairline);border-radius:8px;background:var(--band);overflow:hidden}"
        ".code-viewer.is-clamped .code-lines{max-height:calc(30 * 1.55em);overflow:hidden}"
        ".code-lines{padding:8px 0;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11.5px;line-height:1.55}"
        ".code-line{display:flex;align-items:flex-start;padding:0 12px 0 6px}"
        ".code-line.is-hl{background:var(--soft)}"
        ".code-ln{width:36px;flex-shrink:0;text-align:right;padding-right:10px;color:var(--subtle);user-select:none;font-variant-numeric:tabular-nums}"
        ".code-tx{flex:1;min-width:0;white-space:pre-wrap;overflow-wrap:anywhere;color:var(--text)}"
        ".code-fade{position:absolute;left:0;right:0;bottom:0;height:96px;pointer-events:none;background:linear-gradient(to top,var(--band) 0%,var(--band) 16%,transparent 100%);backdrop-filter:blur(2px);-webkit-backdrop-filter:blur(2px);mask-image:linear-gradient(to top,#000 0%,#000 45%,transparent 100%);-webkit-mask-image:linear-gradient(to top,#000 0%,#000 45%,transparent 100%)}"
        + (
            ".tok-k,.tok-kc,.tok-kd,.tok-kn,.tok-kp,.tok-kr,.tok-kt{color:#ff7b72;font-weight:600}"
            ".tok-s,.tok-sa,.tok-sb,.tok-sc,.tok-dl,.tok-sd,.tok-s2,.tok-se,.tok-sh,.tok-si,.tok-sx,.tok-sr,.tok-s1,.tok-ss{color:#a5d6ff}"
            ".tok-c,.tok-ch,.tok-cm,.tok-cp,.tok-cpf,.tok-c1,.tok-cs{color:#8b949e;font-style:italic}"
            ".tok-nf,.tok-fm,.tok-nc,.tok-ne{color:#d2a8ff}"
            ".tok-mi,.tok-mf,.tok-mh,.tok-mo,.tok-il,.tok-nb,.tok-bp{color:#79c0ff}"
            ".tok-o,.tok-ow,.tok-nt{color:#ff7b72}"
            ".tok-na,.tok-nd{color:#ffa657}"
            if theme == "dark"
            else ".tok-k,.tok-kc,.tok-kd,.tok-kn,.tok-kp,.tok-kr,.tok-kt{color:#cf222e;font-weight:600}"
            ".tok-s,.tok-sa,.tok-sb,.tok-sc,.tok-dl,.tok-sd,.tok-s2,.tok-se,.tok-sh,.tok-si,.tok-sx,.tok-sr,.tok-s1,.tok-ss{color:#0a3069}"
            ".tok-c,.tok-ch,.tok-cm,.tok-cp,.tok-cpf,.tok-c1,.tok-cs{color:#6e7781;font-style:italic}"
            ".tok-nf,.tok-fm,.tok-nc,.tok-ne{color:#8250df}"
            ".tok-mi,.tok-mf,.tok-mh,.tok-mo,.tok-il,.tok-nb,.tok-bp{color:#0550ae}"
            ".tok-o,.tok-ow,.tok-nt{color:#cf222e}"
            ".tok-na,.tok-nd{color:#953800}"
        )
        + ".md-link{color:var(--accent)}"
        # Continuation & Footer
        ".cont-head{display:flex;align-items:center;justify-content:space-between;padding:12px 18px;border-bottom:1px solid var(--hairline)}"
        ".cont-left{display:flex;align-items:center;gap:8px;min-width:0}"
        ".cont-title{font-size:14px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"
        ".cont-page{font-size:12px;color:var(--subtle);font-weight:600}"
        ".body-pad{padding:14px 18px}"
        ".sheet-foot{display:flex;align-items:center;justify-content:space-between;padding:11px 18px;border-top:1px solid var(--hairline);background:var(--band);font-size:11.5px;color:var(--subtle)}"
        ".foot-src{display:inline-flex;align-items:center;gap:6px}"
    )

    return (
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
        f"<style>{css}</style></head><body>"
        f"<article class='sheet'>{header_html}{body_wrapped}{footer_html}</article>"
        "</body></html>"
    )
