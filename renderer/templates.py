from __future__ import annotations

import base64
import re
from html import escape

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
        "bg": "#f4f6fa",
        "card": "#ffffff",
        "text": "#18191c",
        "muted": "#61666d",
        "soft": "#fff1f5",
        "border": "#e3e5e7",
        "radius": "18px",
        "font_scale": "1.6",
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
        "font_scale": "1.58",
    },
    "weibo": {
        "accent": "#ff8200",
        "secondary": "#e66a00",
        "bg": "#f5f4f0",
        "card": "#ffffff",
        "text": "#222222",
        "muted": "#6e6e73",
        "soft": "#fff7ed",
        "border": "#e8e4dc",
        "radius": "16px",
        "font_scale": "1.64",
    },
    "x_twitter": {
        "accent": "#1d9bf0",
        "secondary": "#0f1419",
        "bg": "#eff3f4",
        "card": "#ffffff",
        "text": "#0f1419",
        "muted": "#536471",
        "soft": "#f0f7fc",
        "border": "#cfd9de",
        "radius": "18px",
        "font_scale": "1.62",
    },
    "coolapk": {
        "accent": "#11ab60",
        "secondary": "#0c8549",
        "bg": "#f1f6f3",
        "card": "#ffffff",
        "text": "#1e2421",
        "muted": "#5c6861",
        "soft": "#eefaf3",
        "border": "#dce7e0",
        "radius": "16px",
        "font_scale": "1.62",
    },
    "xiaoheihe": {
        "accent": "#22252a",
        "secondary": "#4f5560",
        "bg": "#eff1f5",
        "card": "#ffffff",
        "text": "#1b1d22",
        "muted": "#626770",
        "soft": "#f3f4f7",
        "border": "#dfe2e8",
        "radius": "16px",
        "font_scale": "1.6",
    },
    "xiaohongshu": {
        "accent": "#ff2442",
        "secondary": "#d81b36",
        "bg": "#faf3f4",
        "card": "#ffffff",
        "text": "#222222",
        "muted": "#6c6366",
        "soft": "#fff1f3",
        "border": "#f0dde0",
        "radius": "20px",
        "font_scale": "1.64",
    },
    "wechat": {
        "accent": "#07c160",
        "secondary": "#059a4c",
        "bg": "#f2f5f3",
        "card": "#fffefb",
        "text": "#222624",
        "muted": "#646d68",
        "soft": "#effaf3",
        "border": "#e0e6e2",
        "radius": "14px",
        "font_scale": "1.72",
    },
    "zhihu": {
        "accent": "#0066ff",
        "secondary": "#0052cc",
        "bg": "#f4f6f9",
        "card": "#ffffff",
        "text": "#191b1f",
        "muted": "#606770",
        "soft": "#f0f5ff",
        "border": "#dfe4ec",
        "radius": "14px",
        "font_scale": "1.72",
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
        "radius": "12px",
        "font_scale": "1.64",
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
        "radius": "14px",
        "font_scale": "1.62",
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
        "radius": "14px",
        "font_scale": "1.64",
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
    "font_scale": "1.6",
}

COUNTS = {
    "stars": "Star",
    "forks": "Fork",
    "view": "播放",
    "danmaku": "弹幕",
    "likes": "赞",
    "like": "赞",
    "coin": "投币",
    "favorite": "收藏",
    "replies": "评论",
    "reply": "评论",
    "retweets": "转发",
    "share": "分享",
    "language": "语言",
    "license": "协议",
    "updated_at": "更新",
    "duration": "时长",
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

PLATFORM_SVGS = {
    "bilibili": "<svg viewBox='0 0 24 24' width='16' height='16' fill='currentColor'><path d='M7.2 3.3 9.5 6h5l2.3-2.7a.9.9 0 1 1 1.4 1.2L16.9 6H19a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3V9a3 3 0 0 1 3-3h2.1L5.8 4.5a.9.9 0 1 1 1.4-1.2ZM5 8a1 1 0 0 0-1 1v8a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1V9a1 1 0 0 0-1-1H5Zm3.5 3.5a1 1 0 0 1 1 1v2a1 1 0 1 1-2 0v-2a1 1 0 0 1 1-1Zm7 0a1 1 0 0 1 1 1v2a1 1 0 1 1-2 0v-2a1 1 0 0 1 1-1Z'/></svg>",
    "github": "<svg viewBox='0 0 24 24' width='16' height='16' fill='currentColor'><path d='M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.8c-2.8.6-3.4-1.2-3.4-1.2-.5-1.1-1.1-1.4-1.1-1.4-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.4 1.1 3 .8.1-.6.3-1.1.6-1.3-2.2-.3-4.6-1.1-4.6-5 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 .9-.3 2.8 1a9.5 9.5 0 0 1 5 0c1.9-1.3 2.8-1 2.8-1 .5 1.4.2 2.4.1 2.7.6.7 1 1.6 1 2.7 0 3.9-2.4 4.7-4.6 5 .4.3.7.9.7 1.9V21c0 .3.2.6.7.5A10 10 0 0 0 12 2Z'/></svg>",
    "x_twitter": "<svg viewBox='0 0 24 24' width='15' height='15' fill='currentColor'><path d='M18.2 3H21l-6.5 7.4L22 21h-5.9l-4.6-6-5.3 6H3.4l7-8L2.8 3H9l4.1 5.5L18.2 3Z'/></svg>",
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
        skin.update(bg="#f4f5f7", card="#ffffff", accent="#334155", soft="#f8fafc", border="#e2e8f0")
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
    if doc.platform == "bilibili" and doc.metadata.get("tname"):
        return f"<span class='pill'>{escape(str(doc.metadata['tname']))}</span>"
    if doc.platform == "nga":
        parts = []
        if doc.metadata.get("forum_name"):
            parts.append(str(doc.metadata["forum_name"]))
        if doc.metadata.get("floor"):
            parts.append(f"#{doc.metadata['floor']}")
        if parts:
            return f"<span class='pill'>{escape(' · '.join(parts))}</span>"
    return ""


def _format_metric(key: str, label: str, value) -> str:
    if key == "duration":
        formatted = format_duration(value)
        if not formatted:
            return ""
        return f"<span class='metric'><b>{escape(label)}</b> {escape(formatted)}</span>"
    if key == "updated_at":
        text = str(value)[:10]
        return f"<span class='metric'><b>{escape(label)}</b> {escape(text)}</span>"
    if key == "language":
        color = LANG_COLORS.get(str(value), "#6e7781")
        return (
            f"<span class='metric'><i class='dot' style='background:{color}'></i>"
            f"<b>{escape(label)}</b> {escape(str(value))}</span>"
        )
    return f"<span class='metric'><b>{escape(label)}</b> {escape(str(value))}</span>"


def _render_block(block, skin: dict[str, str]) -> str:
    if block.image:
        encoded = base64.b64encode(block.image).decode()
        img_tag = f'<img src="data:image/jpeg;base64,{encoded}" alt="">'
        if block.duration:
            return (
                "<div class='video-cover'>"
                + img_tag
                + f"<span class='duration-badge'>▶ {escape(block.duration)}</span></div>"
            )
        return img_tag
    if block.kind == "markdown":
        return f"<div class='md-body'>{render_markdown(block.text)}</div>"
    if block.kind == "callout":
        head = f"<div class='block-title'>{escape(block.title)}</div>" if block.title else ""
        lines = []
        for line in block.text.splitlines():
            match = re.match(r"^\[([0-9:]+)\]\s*(.+)$", line.strip())
            if match:
                lines.append(
                    f"<div class='ts-row'><span class='ts'>{escape(match[1])}</span>"
                    f"<span>{escape(match[2])}</span></div>"
                )
            elif line.strip():
                lines.append(f"<p>{escape(line)}</p>")
        return f"<section class='callout'>{head}{''.join(lines)}</section>"
    if block.kind == "quote":
        head = f"<div class='quote-head'>{escape(block.title)}</div>" if block.title else ""
        return f"<section class='quote-card'>{head}<p>{escape(block.text)}</p></section>"
    if block.kind == "translation":
        head = f"<div class='block-title'>{escape(block.title or '简中译文')}</div>"
        return f"<section class='translation-box'>{head}<p>{escape(block.text)}</p></section>"
    if block.kind == "comments":
        head = f"<div class='block-title'>{escape(block.title or '精选评论')}</div>"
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
    return f"<p>{escape(block.text)}</p>"


def card(doc, blocks, number, total, variant, *, truncated=False, theme="platform"):
    label = LABELS.get(doc.platform, doc.platform)
    skin = _resolve_skin(doc.platform, theme)
    accent = skin["accent"]
    icon_svg = PLATFORM_SVGS.get(doc.platform, "")
    title = escape(doc.title or label)

    content = [_render_block(block, skin) for block in blocks]
    if truncated:
        content.append("<p class='meta'>已达到卡片页数上限，完整内容见原链接。</p>")

    if number == 1:
        byline_items = [doc.author, str(doc.published_at)[:19].replace("T", " ") if doc.published_at else ""]
        if doc.metadata.get("part_title"):
            byline_items.append(f"P{doc.metadata.get('part_index', 1)} · {doc.metadata['part_title']}")
        if doc.floor_target:
            byline_items.append("指定楼层")
        byline = " · ".join(filter(None, byline_items))
        avatar = ""
        if doc.platform in {"weibo", "x_twitter", "coolapk", "xiaohongshu", "xiaoheihe"} and doc.author:
            initial = escape(doc.author.strip()[:1].upper())
            avatar = f"<span class='avatar'>{initial}</span>"
        metrics_list = [
            _format_metric(key, m_label, doc.metadata[key])
            for key, m_label in COUNTS.items()
            if doc.metadata.get(key) is not None and doc.metadata.get(key) != ""
        ]
        if doc.platform == "github" and doc.metadata.get("topics"):
            metrics_list.extend(
                f"<span class='topic-tag'>#{escape(str(t))}</span>" for t in doc.metadata["topics"][:4]
            )
        metrics_html = f"<aside class='meta'>{''.join(metrics_list)}</aside>" if metrics_list else ""
        header_html = (
            f"<div class='head-row'><div class='brand'>{icon_svg}<span>{escape(label)}</span></div>"
            f"{_status_pill(doc)}</div>"
            f"<h1 class='{'mono' if doc.platform == 'github' else ''}'>{title}</h1>"
            f"<div class='byline'>{avatar}<span class='meta'>{escape(byline)}</span></div>"
            f"{metrics_html}"
        )
    else:
        short_title = escape((doc.title or label)[:46])
        header_html = (
            f"<div class='cont-head'><span class='brand'>{icon_svg}<span>{escape(label)}</span></span>"
            f"<span class='cont-title'>{short_title}</span></div>"
        )

    code_bg = "#21262d" if theme == "dark" else "#f0f2f5"
    return f"""<!doctype html><html lang='zh-CN'><meta charset='utf-8'><style>
* {{box-sizing:border-box}}
body {{margin:0;padding:22px;background:{skin["bg"]};color:{skin["text"]};
  font:22px/{skin["font_scale"]} "PingFang SC","Hiragino Sans GB","Noto Sans CJK SC","WenQuanYi Zen Hei","Microsoft YaHei",sans-serif}}
main {{background:{skin["card"]};border-radius:{skin["radius"]};border:1px solid {skin["border"]};
  border-top:6px solid {accent};padding:28px 34px 20px;overflow-wrap:anywhere;box-shadow:0 4px 14px rgba(0,0,0,0.06)}}
.head-row,.cont-head {{display:flex;align-items:center;justify-content:space-between;gap:12px}}
.brand {{display:inline-flex;align-items:center;gap:7px;color:{accent};font-size:16px;font-weight:700}}
.cont-head {{padding-bottom:10px;border-bottom:1px solid {skin["border"]};margin-bottom:14px}}
.cont-title {{color:{skin["muted"]};font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
h1 {{font-size:29px;line-height:1.32;margin:8px 0 10px;font-weight:700}}
h1.mono {{font-family:"JetBrains Mono","WenQuanYi Zen Hei Mono",ui-monospace,monospace;font-size:26px}}
.byline {{display:flex;align-items:center;gap:10px;margin-bottom:6px}}
.avatar {{width:30px;height:30px;border-radius:50%;background:{accent};color:#fff;
  display:inline-flex;align-items:center;justify-content:center;font-size:15px;font-weight:700;flex-shrink:0}}
.meta {{color:{skin["muted"]};font-size:16px}}
aside.meta {{display:flex;flex-wrap:wrap;gap:6px 14px;margin:10px 0 14px;padding:8px 12px;
  background:{skin["soft"]};border-radius:10px}}
.metric {{display:inline-flex;align-items:center;gap:4px}}
.dot {{width:9px;height:9px;border-radius:50%;display:inline-block}}
.topic-tag {{color:{accent};font-size:14px}}
.pill {{padding:2px 10px;border-radius:999px;font-size:14px;font-weight:600;background:{skin["soft"]};color:{accent};border:1px solid {skin["border"]}}}
.pill-green {{background:#dafbe1;color:#1a7f37;border-color:#aceebb}}
.pill-purple {{background:#fbefff;color:#8250df;border-color:#d8b9ff}}
.pill-red {{background:#ffebe9;color:#cf222e;border-color:#ffcecb}}
.pill-blue {{background:#ddf4ff;color:#0969da;border-color:#9cd7ff}}
p {{margin:12px 0;white-space:pre-wrap}}
img {{display:block;max-width:100%;max-height:900px;object-fit:contain;margin:14px auto;border-radius:10px}}
.video-cover {{position:relative;margin:12px 0 16px}}
.video-cover img {{width:100%;aspect-ratio:16/9;object-fit:cover;margin:0;border-radius:12px}}
.duration-badge {{position:absolute;right:12px;bottom:12px;background:rgba(0,0,0,0.74);color:#fff;
  padding:3px 10px;border-radius:8px;font-size:15px;font-weight:600;letter-spacing:0.4px}}
.md-body h3,.md-body h4 {{margin:16px 0 8px;line-height:1.35;color:{skin["text"]}}}
.md-body h3 {{font-size:23px;border-bottom:1px solid {skin["border"]};padding-bottom:4px}}
.md-body h4 {{font-size:21px}}
.md-body ul {{margin:10px 0;padding-left:24px}}
.md-body li {{margin:5px 0}}
.md-body blockquote {{margin:12px 0;padding:6px 14px;border-left:4px solid {accent};color:{skin["muted"]};background:{skin["soft"]};border-radius:0 8px 8px 0}}
.md-body code,code {{font-family:"JetBrains Mono","WenQuanYi Zen Hei Mono",ui-monospace,monospace;font-size:18px;
  background:{code_bg};padding:1px 6px;border-radius:6px}}
.md-body pre {{background:{code_bg};padding:12px 14px;border-radius:10px;overflow-x:auto;white-space:pre-wrap;margin:12px 0;border:1px solid {skin["border"]}}}
.md-body pre code {{background:none;padding:0;font-size:17px}}
.callout {{margin:14px 0;padding:14px 16px;background:{skin["soft"]};border-left:4px solid {accent};border-radius:10px}}
.block-title {{font-size:16px;font-weight:700;color:{accent};margin-bottom:8px}}
.ts-row {{display:flex;gap:10px;margin:7px 0;align-items:flex-start}}
.ts {{font-family:"JetBrains Mono","WenQuanYi Zen Hei Mono",ui-monospace,monospace;font-size:14px;
  background:{accent};color:#fff;padding:1px 7px;border-radius:6px;flex-shrink:0;margin-top:4px}}
.quote-card {{margin:14px 0;padding:12px 16px;border:1px solid {skin["border"]};border-left:4px solid {skin["secondary"]};
  background:{skin["soft"]};border-radius:10px}}
.quote-head {{font-size:16px;font-weight:700;color:{skin["muted"]};margin-bottom:6px}}
.translation-box {{margin:14px 0;padding:12px 16px;border-top:1px dashed {skin["border"]};background:{skin["soft"]};border-radius:10px}}
.comments-box {{margin:16px 0 6px;padding:14px 16px;background:{skin["soft"]};border-radius:12px;border:1px solid {skin["border"]}}}
.comment-item {{padding:8px 0;border-bottom:1px solid {skin["border"]}}}
.comment-item:last-child {{border-bottom:none;padding-bottom:0}}
.c-author {{font-size:16px;font-weight:700;color:{accent}}}
.c-body {{font-size:19px;margin-top:2px;white-space:pre-wrap}}
footer {{border-top:1px solid {skin["border"]};padding-top:9px;margin-top:18px;display:flex;justify-content:space-between;color:{skin["muted"]};font-size:15px}}
</style><main>{header_html}{"".join(content)}<footer><span>{escape(variant)}</span><span>{number} / {total}</span></footer></main></html>"""
