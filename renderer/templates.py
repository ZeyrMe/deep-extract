from __future__ import annotations

import base64
import re
from html import escape
from urllib.parse import urlsplit

from .icons import icon, platform_icon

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

LAYOUT_MODES = {
    "bilibili": "video",
    "douyin": "video",
    "github": "github",
    "xiaohongshu": "gallery",
    "coolapk": "gallery",
    "xiaoheihe": "gallery",
    "weibo": "social",
    "x_twitter": "social",
    "wechat": "article",
    "zhihu": "article",
    "nga": "article",
    "tieba": "article",
    "douban": "article",
}

SKINS = {
    "bilibili": {
        "accent": "#fb7299",
        "secondary": "#00aeec",
        "bg": "#f4f6fa",
        "card": "#ffffff",
        "text": "#18191c",
        "muted": "#61666d",
        "soft": "#fff2f6",
        "border": "#eceef2",
        "radius": "18px",
        "font_scale": "1.68",
    },
    "github": {
        "accent": "#0969da",
        "secondary": "#1f2328",
        "bg": "#f6f8fa",
        "card": "#ffffff",
        "text": "#1f2328",
        "muted": "#59636e",
        "soft": "#f6f8fa",
        "border": "#d1d9e0",
        "radius": "14px",
        "font_scale": "1.64",
    },
    "weibo": {
        "accent": "#ff8200",
        "secondary": "#e66a00",
        "bg": "#f5f4f0",
        "card": "#ffffff",
        "text": "#222222",
        "muted": "#6e6e73",
        "soft": "#fff7ee",
        "border": "#ebe6dd",
        "radius": "18px",
        "font_scale": "1.68",
    },
    "x_twitter": {
        "accent": "#1d9bf0",
        "secondary": "#0f1419",
        "bg": "#eff3f4",
        "card": "#ffffff",
        "text": "#0f1419",
        "muted": "#536471",
        "soft": "#f2f8fd",
        "border": "#e1e8ed",
        "radius": "18px",
        "font_scale": "1.66",
    },
    "coolapk": {
        "accent": "#11ab60",
        "secondary": "#0c8549",
        "bg": "#eff5f1",
        "card": "#ffffff",
        "text": "#1c231f",
        "muted": "#5c6861",
        "soft": "#eef9f2",
        "border": "#dfe9e2",
        "radius": "18px",
        "font_scale": "1.68",
    },
    "xiaoheihe": {
        "accent": "#1c1f24",
        "secondary": "#4f5560",
        "bg": "#edf0f4",
        "card": "#ffffff",
        "text": "#191c22",
        "muted": "#616770",
        "soft": "#f3f4f7",
        "border": "#e2e5eb",
        "radius": "18px",
        "font_scale": "1.68",
    },
    "xiaohongshu": {
        "accent": "#ff2442",
        "secondary": "#d81b36",
        "bg": "#f8f2f3",
        "card": "#ffffff",
        "text": "#222222",
        "muted": "#6e6366",
        "soft": "#fff2f4",
        "border": "#f0e1e4",
        "radius": "20px",
        "font_scale": "1.7",
    },
    "wechat": {
        "accent": "#07c160",
        "secondary": "#059a4c",
        "bg": "#f2f4f3",
        "card": "#ffffff",
        "text": "#1f2321",
        "muted": "#6e7671",
        "soft": "#f1f9f4",
        "border": "#e4ebe6",
        "radius": "16px",
        "font_scale": "1.76",
    },
    "zhihu": {
        "accent": "#0066ff",
        "secondary": "#0052cc",
        "bg": "#f4f6f9",
        "card": "#ffffff",
        "text": "#191b1f",
        "muted": "#646c77",
        "soft": "#f2f6ff",
        "border": "#e2e7f0",
        "radius": "16px",
        "font_scale": "1.75",
    },
    "nga": {
        "accent": "#591804",
        "secondary": "#9a2a0b",
        "bg": "#f2e5c6",
        "card": "#fff8e6",
        "text": "#2f1b0c",
        "muted": "#6f4e37",
        "soft": "#f9efd6",
        "border": "#d9c89e",
        "radius": "14px",
        "font_scale": "1.68",
    },
    "tieba": {
        "accent": "#3385ff",
        "secondary": "#2468d4",
        "bg": "#f2f5fa",
        "card": "#ffffff",
        "text": "#1f242c",
        "muted": "#5d6774",
        "soft": "#eef4ff",
        "border": "#dce4ef",
        "radius": "16px",
        "font_scale": "1.68",
    },
    "douban": {
        "accent": "#00b51d",
        "secondary": "#078c1d",
        "bg": "#f2f7f2",
        "card": "#ffffff",
        "text": "#1f251f",
        "muted": "#5c685c",
        "soft": "#eef9ef",
        "border": "#d9e7da",
        "radius": "16px",
        "font_scale": "1.7",
    },
}

DEFAULT_SKIN = {
    "accent": "#345e70",
    "secondary": "#254552",
    "bg": "#ece8df",
    "card": "#fffdf8",
    "text": "#202832",
    "muted": "#515e68",
    "soft": "#f4f1ea",
    "border": "#d6d3c9",
    "radius": "16px",
    "font_scale": "1.68",
}

COUNTS = {
    "stars": ("Star", "star"),
    "forks": ("Fork", "git_fork"),
    "view": ("播放", "play"),
    "danmaku": ("弹幕", "message_square"),
    "likes": ("赞", "thumbs_up"),
    "like": ("赞", "heart"),
    "coin": ("投币", "coins"),
    "favorite": ("收藏", "bookmark"),
    "replies": ("评论", "message_square"),
    "reply": ("评论", "message_square"),
    "retweets": ("转发", "repeat"),
    "share": ("分享", "share"),
    "language": ("语言", ""),
    "license": ("协议", "scale"),
    "updated_at": ("更新", "clock"),
    "duration": ("时长", "clock"),
}

LANG_COLORS = {
    "Python": "#3572A5",
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "Go": "#00ADD8",
    "Rust": "#DEA584",
    "C++": "#F34B7D",
    "Java": "#B07219",
    "Kotlin": "#A97BFF",
    "Swift": "#F05138",
}

FENCE_RE = re.compile(r"```([A-Za-z0-9_+-]*)\n(.*?)```", re.S)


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
        num = int(value)
    except (TypeError, ValueError):
        return str(value)
    if num >= 10000:
        return f"{num / 10000:.1f}万".replace(".0万", "万")
    return str(num)


def _inline_md(escaped_text: str) -> str:
    tokens: list[str] = []

    def stash_code(match):
        tokens.append(f"<code>{match.group(1)}</code>")
        return f"\x00CODE{len(tokens) - 1}\x00"

    text = re.sub(r"`([^`\n]+)`", stash_code, escaped_text)
    text = re.sub(r"\*\*([^\n*]+?)\*\*", r"<strong>\1</strong>", text)
    for idx, code_html in enumerate(tokens):
        text = text.replace(f"\x00CODE{idx}\x00", code_html)
    return text


def render_markdown(text: str) -> str:
    parts: list[str] = []
    cursor = 0
    for match in FENCE_RE.finditer(text or ""):
        if match.start() > cursor:
            parts.append(_render_md_prose(text[cursor : match.start()]))
        code = escape(match.group(2).rstrip("\n"))
        parts.append(f"<pre><code>{code}</code></pre>")
        cursor = match.end()
    if cursor < len(text or ""):
        parts.append(_render_md_prose((text or "")[cursor:]))
    return "".join(parts)


def _render_md_prose(text: str) -> str:
    out: list[str] = []
    list_items: list[str] = []
    para_lines: list[str] = []

    def flush_para():
        if para_lines:
            out.append(f"<p>{'<br>'.join(_inline_md(escape(line)) for line in para_lines)}</p>")
            para_lines.clear()

    def flush_list():
        if list_items:
            out.append(
                "<ul>" + "".join(f"<li>{_inline_md(escape(item))}</li>" for item in list_items) + "</ul>"
            )
            list_items.clear()

    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            flush_para()
            flush_list()
            continue
        if stripped.startswith(("### ", "## ", "# ")):
            flush_para()
            flush_list()
            level = 4 if stripped.startswith("### ") else 3
            heading = stripped.lstrip("#").strip()
            out.append(f"<h{level}>{_inline_md(escape(heading))}</h{level}>")
        elif stripped.startswith("> "):
            flush_para()
            flush_list()
            out.append(f"<blockquote>{_inline_md(escape(stripped[2:].strip()))}</blockquote>")
        elif stripped.startswith(("- ", "* ")):
            flush_para()
            list_items.append(stripped[2:].strip())
        else:
            flush_list()
            para_lines.append(raw_line)
    flush_para()
    flush_list()
    return "".join(out)


def _resolve_skin(platform: str, theme: str) -> dict[str, str]:
    skin = dict(SKINS.get(platform, DEFAULT_SKIN))
    if theme == "minimal":
        skin.update(bg="#f4f5f7", card="#ffffff", accent="#334155", soft="#f8fafc", border="#e5e7eb")
    elif theme == "dark":
        skin.update(
            bg="#0d1117",
            card="#161b22",
            text="#e6edf3",
            muted="#8b949e",
            soft="#1f2630",
            border="#30363d",
        )
    return skin


def _status_pill(doc) -> str:
    if doc.platform == "github":
        state = str(doc.metadata.get("state") or "").lower()
        kind = str(doc.metadata.get("kind") or "")
        if state == "merged":
            return "<span class='pill pill-purple'>Merged</span>"
        if state == "open":
            return "<span class='pill pill-green'>Open</span>"
        if state == "closed":
            return "<span class='pill pill-red'>Closed</span>"
        if kind == "release" and doc.metadata.get("tag"):
            return f"<span class='pill pill-blue'>{escape(str(doc.metadata['tag']))}</span>"
    if doc.platform == "bilibili":
        kind = str(doc.metadata.get("kind") or "")
        label = doc.metadata.get("tname") or ("动态" if kind == "dynamic" else "")
        if label:
            return f"<span class='pill'>{escape(str(label))}</span>"
    if doc.platform == "nga":
        parts = []
        if doc.metadata.get("forum_name"):
            parts.append(str(doc.metadata["forum_name"]))
        if doc.metadata.get("floor"):
            parts.append(f"#{doc.metadata['floor']}")
        if parts:
            return f"<span class='pill'>{escape(' · '.join(parts))}</span>"
    if doc.platform == "zhihu" and doc.metadata.get("kind"):
        kind_map = {"answer": "知乎回答", "article": "知乎专栏", "question": "知乎提问"}
        text = kind_map.get(str(doc.metadata["kind"]), "")
        if text:
            return f"<span class='pill'>{escape(text)}</span>"
    return ""


def _format_metric(key: str, label: str, icon_name: str, value) -> str:
    if key == "duration":
        formatted = format_duration(value)
        if not formatted:
            return ""
        return f"<span class='metric'>{icon(icon_name, 13)}<b>{escape(formatted)}</b></span>"
    if key == "updated_at":
        text = str(value)[:10]
        return f"<span class='metric'>{icon(icon_name, 13)}<span>{escape(text)}</span></span>"
    if key == "language":
        color = LANG_COLORS.get(str(value), "#6e7781")
        return f"<span class='metric'><i class='dot' style='background:{color}'></i><b>{escape(str(value))}</b></span>"
    num = _compact_num(value)
    svg = icon(icon_name, 13)
    return f"<span class='metric'>{svg}<b>{escape(num)}</b><span class='m-lbl'>{escape(label)}</span></span>"


def _metrics_html(doc) -> str:
    items = [
        _format_metric(key, m_label, m_icon, doc.metadata[key])
        for key, (m_label, m_icon) in COUNTS.items()
        if doc.metadata.get(key) is not None and doc.metadata.get(key) != ""
    ]
    if doc.platform == "github" and doc.metadata.get("topics"):
        items.extend(f"<span class='topic-tag'>#{escape(str(t))}</span>" for t in doc.metadata["topics"][:4])
    items = [item for item in items if item]
    return f"<aside class='metrics-bar'>{''.join(items)}</aside>" if items else ""


def _byline_str(doc) -> list[str]:
    parts = []
    if doc.published_at:
        parts.append(str(doc.published_at)[:16].replace("T", " "))
    if doc.metadata.get("part_title"):
        parts.append(f"P{doc.metadata.get('part_index', 1)} · {doc.metadata['part_title']}")
    if doc.floor_target:
        parts.append("指定楼层")
    return parts


def _render_gallery_dots(total_images: int) -> str:
    if total_images <= 1:
        return ""
    dots = ["<span class='dot-item active'></span>"] + ["<span class='dot-item'></span>"] * (
        min(total_images, 9) - 1
    )
    return f"<div class='gallery-dots'>{''.join(dots)}</div>"


def _render_block(block, *, inside_body: bool = True) -> str:
    if block.image:
        encoded = base64.b64encode(block.image).decode()
        img_tag = f'<img src="data:image/jpeg;base64,{encoded}" alt="">'
        if block.duration:
            return (
                "<div class='video-cover'>"
                + img_tag
                + f"<span class='duration-badge'>{icon('play', 12)}<span>{escape(block.duration)}</span></span></div>"
            )
        if block.is_hero:
            badge = (
                f"<span class='gallery-badge'>{icon('images', 12)}<span>1 / {block.total_images}</span></span>"
                if block.total_images > 1
                else ""
            )
            dots = _render_gallery_dots(block.total_images)
            return f"<div class='hero-media'>{img_tag}{badge}{dots}</div>"
        return f"<figure class='inline-media'>{img_tag}</figure>"
    if block.kind == "markdown":
        return f"<div class='md-body'>{render_markdown(block.text)}</div>"
    if block.kind == "callout":
        head = (
            f"<div class='block-title'>{icon('sparkles', 14)}<span>{escape(block.title)}</span></div>"
            if block.title
            else ""
        )
        lines = []
        for line in block.text.splitlines():
            match = re.match(r"^\[([0-9:]+)\]\s*(.+)$", line.strip())
            if match:
                lines.append(
                    f"<div class='ts-row'><span class='ts'>{escape(match[1])}</span>"
                    f"<span class='ts-text'>{escape(match[2])}</span></div>"
                )
            elif line.strip():
                lines.append(f"<p>{escape(line)}</p>")
        return f"<section class='callout'>{head}{''.join(lines)}</section>"
    if block.kind == "quote":
        head = f"<div class='quote-head'>{escape(block.title)}</div>" if block.title else ""
        return f"<section class='quote-card'>{head}<p>{escape(block.text)}</p></section>"
    if block.kind == "translation":
        head = f"<div class='block-title'>{icon('languages', 14)}<span>{escape(block.title or '简中译文')}</span></div>"
        return f"<section class='translation-box'>{head}<p>{escape(block.text)}</p></section>"
    if block.kind == "comments":
        head = f"<div class='block-title'>{icon('message_square', 14)}<span>{escape(block.title or '精选评论')}</span></div>"
        items = []
        for entry in [part.strip() for part in block.text.split("\n\n") if part.strip()]:
            if " · " in entry:
                author, body = entry.split(" · ", 1)
                items.append(
                    f"<div class='comment-item'><span class='c-author'>{escape(author)}</span>"
                    f"<div class='c-body'>{escape(body)}</div></div>"
                )
            else:
                items.append(f"<div class='comment-item'><div class='c-body'>{escape(entry)}</div></div>")
        return f"<section class='comments-box'>{head}{''.join(items)}</section>"
    return f"<p class='prose'>{escape(block.text)}</p>"


def _author_bar(doc, *, show_avatar: bool = True, extra_tag: str = "") -> str:
    author = escape(doc.author or "")
    sub = escape(" · ".join(_byline_str(doc)))
    if not author and not sub:
        return ""
    avatar = ""
    if show_avatar and author:
        initial = escape((doc.author or "").strip()[:1].upper())
        avatar = f"<span class='avatar'>{initial}</span>"
    badge = f"<span class='up-badge'>{escape(extra_tag)}</span>" if extra_tag else ""
    name_line = f"<div class='author-name'>{badge}<span>{author}</span></div>" if author else ""
    sub_line = f"<div class='author-sub'>{sub}</div>" if sub else ""
    return f"<div class='byline'>{avatar}<div class='author-meta'>{name_line}{sub_line}</div></div>"


def card(doc, blocks, number, total, variant, *, truncated=False, theme="platform"):
    label = LABELS.get(doc.platform, doc.platform)
    mode = LAYOUT_MODES.get(doc.platform, "article")
    if doc.platform == "bilibili" and doc.metadata.get("kind") == "dynamic":
        mode = "social"
    elif doc.platform == "bilibili" and doc.metadata.get("kind") == "cv":
        mode = "article"

    skin = _resolve_skin(doc.platform, theme)
    accent = skin["accent"]
    plat_svg = platform_icon(doc.platform, 16)
    title = escape(doc.title or "")

    top_hero_html = ""
    body_blocks = list(blocks)
    if number == 1 and mode == "gallery" and body_blocks and body_blocks[0].is_hero:
        top_hero_html = _render_block(body_blocks.pop(0), inside_body=False)

    main_blocks = [b for b in body_blocks if b.kind != "comments"]
    comment_blocks = [b for b in body_blocks if b.kind == "comments"]
    main_html = [_render_block(block) for block in main_blocks]
    comment_html = [_render_block(block) for block in comment_blocks]
    if truncated:
        main_html.append("<p class='meta'>已达到卡片页数上限，完整内容见原链接。</p>")

    metrics = _metrics_html(doc) if number == 1 else ""
    if number == 1:
        brand_bar = (
            f"<div class='head-row'><div class='brand'>{plat_svg}<span>{escape(label)}</span></div>"
            f"{_status_pill(doc)}</div>"
        )
        if mode == "gallery":
            title_html = f"<h1>{title}</h1>" if title else ""
            header_html = (
                f"{brand_bar}{top_hero_html}"
                f"<div class='card-body-head'>{_author_bar(doc, show_avatar=True)}{title_html}</div>"
            )
            body_html = "".join(main_html) + metrics + "".join(comment_html)
        elif mode == "social":
            author_bar = _author_bar(doc, show_avatar=True)
            title_html = f"<h2>{title}</h2>" if title else ""
            header_html = f"{brand_bar}{author_bar}{title_html}"
            body_html = "".join(main_html) + metrics + "".join(comment_html)
        elif mode == "video":
            video_cover_html = ""
            if main_html and main_blocks and main_blocks[0].image and main_blocks[0].duration:
                video_cover_html = main_html.pop(0)
            title_html = f"<h1>{title or escape(label)}</h1>"
            up_bar = _author_bar(doc, show_avatar=True, extra_tag="UP" if doc.platform == "bilibili" else "")
            header_html = f"{brand_bar}{video_cover_html}{title_html}{up_bar}{metrics}"
            body_html = "".join(main_html) + "".join(comment_html)
        elif mode == "github":
            title_html = f"<h1 class='mono'>{title or escape(label)}</h1>"
            header_html = f"{brand_bar}{title_html}{_author_bar(doc, show_avatar=False)}{metrics}"
            body_html = "".join(main_html) + "".join(comment_html)
        else:
            title_html = f"<h1>{title or escape(label)}</h1>"
            header_html = f"{brand_bar}{title_html}{_author_bar(doc, show_avatar=False)}{metrics}"
            body_html = "".join(main_html) + "".join(comment_html)
    else:
        short_title = escape((doc.title or label)[:38])
        header_html = (
            f"<div class='cont-head'><span class='brand'>{plat_svg}<span>{escape(label)}</span></span>"
            f"<span class='cont-title'>{short_title}</span></div>"
        )
        body_html = "".join(main_html) + "".join(comment_html)

    host = urlsplit(doc.canonical_url or doc.url).netloc or label
    footer_right = f"<span>{number} / {total}</span>" if total > 1 else f"<span>{escape(label)}</span>"
    code_bg = "#21262d" if theme == "dark" else "#f3f5f8"

    return f"""<!doctype html><html lang='zh-CN'><meta charset='utf-8'><style>
* {{box-sizing:border-box}}
body {{margin:0;padding:16px;background:{skin["bg"]};color:{skin["text"]};
  font:16px/{skin["font_scale"]} "WenQuanYi Zen Hei","PingFang SC","Hiragino Sans GB","Noto Sans CJK SC","Microsoft YaHei",sans-serif;
  -webkit-font-smoothing:antialiased}}
main {{background:{skin["card"]};border-radius:{skin["radius"]};border:1px solid {skin["border"]};
  padding:20px 22px 16px;overflow-wrap:anywhere;box-shadow:0 8px 24px rgba(15,23,42,0.06);
  position:relative;overflow:hidden}}
main::before {{content:"";position:absolute;top:0;left:0;right:0;height:4px;
  background:linear-gradient(90deg,{accent},{skin["secondary"]})}}
.head-row,.cont-head {{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px}}
.brand {{display:inline-flex;align-items:center;gap:6px;color:{accent};font-size:13px;font-weight:700;letter-spacing:0.2px}}
.plat-svg,.lucide {{flex-shrink:0;vertical-align:middle}}
.cont-head {{padding-bottom:10px;border-bottom:1px solid {skin["border"]};margin-bottom:14px}}
.cont-title {{color:{skin["muted"]};font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
h1 {{font-size:21px;line-height:1.38;margin:4px 0 10px;font-weight:700;letter-spacing:-0.1px}}
h1.mono {{font-family:"WenQuanYi Zen Hei Mono","JetBrains Mono",ui-monospace,monospace;font-size:19px}}
h2 {{font-size:18px;line-height:1.4;margin:8px 0 8px;font-weight:700}}
.byline {{display:flex;align-items:center;gap:10px;margin:8px 0 10px}}
.avatar {{width:32px;height:32px;border-radius:50%;background:linear-gradient(135deg,{accent},{skin["secondary"]});color:#fff;
  display:inline-flex;align-items:center;justify-content:center;font-size:13px;font-weight:700;flex-shrink:0}}
.author-meta {{min-width:0;display:flex;flex-direction:column;gap:1px}}
.author-name {{display:flex;align-items:center;gap:6px;font-size:14px;font-weight:700;color:{skin["text"]}}}
.author-sub {{font-size:12px;color:{skin["muted"]}}}
.up-badge {{display:inline-block;padding:0 5px;border-radius:4px;font-size:10px;font-weight:700;
  color:{accent};border:1px solid {accent};line-height:1.45}}
.meta {{color:{skin["muted"]};font-size:13px}}
.metrics-bar {{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;margin:10px 0 14px;
  padding:9px 12px;background:{skin["soft"]};border-radius:12px;border:1px solid {skin["border"]}}}
.metric {{display:inline-flex;align-items:center;gap:4px;font-size:12.5px;color:{skin["muted"]}}}
.metric b {{color:{skin["text"]};font-weight:700}}
.m-lbl {{color:{skin["muted"]};font-size:12px}}
.dot {{width:8px;height:8px;border-radius:50%;display:inline-block}}
.topic-tag {{color:{accent};font-size:12px;font-weight:600}}
.pill {{padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600;background:{skin["soft"]};color:{accent};border:1px solid {skin["border"]}}}
.pill-green {{background:#dafbe1;color:#1a7f37;border-color:#aceebb}}
.pill-purple {{background:#fbefff;color:#8250df;border-color:#d8b9ff}}
.pill-red {{background:#ffebe9;color:#cf222e;border-color:#ffcecb}}
.pill-blue {{background:#ddf4ff;color:#0969da;border-color:#9cd7ff}}
p.prose,p {{margin:10px 0;white-space:pre-wrap;word-break:break-word}}
.inline-media {{margin:12px 0}}
.inline-media img,img {{display:block;max-width:100%;max-height:760px;object-fit:contain;margin:0 auto;border-radius:12px}}
.hero-media {{position:relative;margin:4px -22px 14px;background:{skin["soft"]};overflow:hidden}}
.hero-media img {{width:100%;max-height:580px;object-fit:cover;margin:0;border-radius:0}}
.gallery-badge {{position:absolute;top:10px;right:12px;display:inline-flex;align-items:center;gap:4px;
  background:rgba(15,23,42,0.68);color:#fff;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:600}}
.gallery-dots {{position:absolute;left:0;right:0;bottom:10px;display:flex;justify-content:center;gap:5px}}
.dot-item {{width:6px;height:6px;border-radius:50%;background:rgba(255,255,255,0.45)}}
.dot-item.active {{width:14px;border-radius:999px;background:#fff}}
.card-body-head {{margin-bottom:6px}}
.video-cover {{position:relative;margin:4px 0 12px;border-radius:14px;overflow:hidden;border:1px solid {skin["border"]}}}
.video-cover img {{width:100%;aspect-ratio:16/9;object-fit:cover;margin:0;border-radius:0}}
.duration-badge {{position:absolute;right:10px;bottom:10px;display:inline-flex;align-items:center;gap:4px;
  background:rgba(0,0,0,0.74);color:#fff;padding:3px 9px;border-radius:8px;font-size:12px;font-weight:600}}
.md-body h3,.md-body h4 {{margin:16px 0 8px;line-height:1.35;color:{skin["text"]}}}
.md-body h3 {{font-size:18px;border-bottom:1px solid {skin["border"]};padding-bottom:4px}}
.md-body h4 {{font-size:16.5px}}
.md-body ul {{margin:8px 0;padding-left:20px}}
.md-body li {{margin:4px 0}}
.md-body blockquote {{margin:10px 0;padding:8px 12px;border-left:3px solid {accent};color:{skin["muted"]};background:{skin["soft"]};border-radius:0 8px 8px 0}}
.md-body code,code {{font-family:"WenQuanYi Zen Hei Mono","JetBrains Mono",ui-monospace,monospace;font-size:13.5px;
  background:{code_bg};padding:1px 5px;border-radius:5px}}
.md-body pre {{background:{code_bg};padding:10px 12px;border-radius:10px;overflow-x:auto;white-space:pre-wrap;margin:10px 0;border:1px solid {skin["border"]}}}
.md-body pre code {{background:none;padding:0;font-size:13px;line-height:1.55}}
.callout {{margin:12px 0;padding:12px 14px;background:{skin["soft"]};border-left:3.5px solid {accent};border-radius:12px}}
.block-title {{display:flex;align-items:center;gap:6px;font-size:13.5px;font-weight:700;color:{accent};margin-bottom:8px}}
.ts-row {{display:flex;gap:8px;margin:6px 0;align-items:flex-start}}
.ts {{font-family:"WenQuanYi Zen Hei Mono","JetBrains Mono",ui-monospace,monospace;font-size:11.5px;
  background:{accent};color:#fff;padding:1px 6px;border-radius:5px;flex-shrink:0;margin-top:3px}}
.ts-text {{font-size:14.5px}}
.quote-card {{margin:12px 0;padding:10px 14px;border:1px solid {skin["border"]};border-left:3.5px solid {skin["secondary"]};
  background:{skin["soft"]};border-radius:10px}}
.quote-head {{font-size:13px;font-weight:700;color:{skin["muted"]};margin-bottom:4px}}
.translation-box {{margin:12px 0;padding:10px 14px;border-top:1px dashed {skin["border"]};background:{skin["soft"]};border-radius:10px}}
.comments-box {{margin:14px 0 4px;padding:12px 14px;background:{skin["soft"]};border-radius:12px;border:1px solid {skin["border"]}}}
.comment-item {{padding:7px 0;border-bottom:1px solid {skin["border"]}}}
.comment-item:last-child {{border-bottom:none;padding-bottom:0}}
.c-author {{font-size:13px;font-weight:700;color:{accent}}}
.c-body {{font-size:14.5px;margin-top:2px;white-space:pre-wrap;line-height:1.58}}
footer {{border-top:1px solid {skin["border"]};padding-top:10px;margin-top:16px;display:flex;justify-content:space-between;align-items:center;color:{skin["muted"]};font-size:12px}}
.footer-domain {{display:inline-flex;align-items:center;gap:5px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
</style><main>{header_html}{body_html}<footer><span class='footer-domain'>{icon("link", 12)}<span>{escape(host)}</span></span>{footer_right}</footer></main></html>"""
