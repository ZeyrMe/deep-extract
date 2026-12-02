from __future__ import annotations

BILI_TV_BODY = (
    "<path d='M7.2 3.3 9.5 6h5l2.3-2.7a.9.9 0 1 1 1.4 1.2L16.9 6H19a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H5"
    "a3 3 0 0 1-3-3V9a3 3 0 0 1 3-3h2.1L5.8 4.5a.9.9 0 1 1 1.4-1.2ZM5 8a1 1 0 0 0-1 1v8a1 1 0 0 0 1 1h14"
    "a1 1 0 0 0 1-1V9a1 1 0 0 0-1-1H5Zm3.5 3.5a1 1 0 0 1 1 1v2a1 1 0 1 1-2 0v-2a1 1 0 0 1 1-1Zm7 0"
    "a1 1 0 0 1 1 1v2a1 1 0 1 1-2 0v-2a1 1 0 0 1 1-1Z'/>"
)

UI_ICONS: dict[str, str] = {
    "play": "<polygon points='6 3 20 12 6 21 6 3'/>",
    "message_square": "<path d='M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z'/>",
    "heart": "<path d='M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z'/>",
    "thumbs_up": "<path d='M7 10v12'/><path d='M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z'/>",
    "coins": "<circle cx='8' cy='8' r='6'/><path d='M18.09 10.37A6 6 0 1 1 10.34 18'/><path d='M7 6h1v4'/><path d='m16.71 13.88.7.71-2.82 2.82'/>",
    "star": "<polygon points='12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2'/>",
    "git_fork": "<circle cx='12' cy='18' r='3'/><circle cx='6' cy='6' r='3'/><circle cx='18' cy='6' r='3'/><path d='M18 9v2c0 .6-.4 1-1 1H7c-.6 0-1-.4-1-1V9'/><path d='M12 12v3'/>",
    "git_pull_request": "<circle cx='18' cy='18' r='3'/><circle cx='6' cy='6' r='3'/><path d='M13 6h3a2 2 0 0 1 2 2v7'/><line x1='6' x2='6' y1='9' y2='21'/>",
    "git_merge": "<circle cx='18' cy='18' r='3'/><circle cx='6' cy='6' r='3'/><path d='M6 21V9a9 9 0 0 0 9 9'/>",
    "circle_dot": "<circle cx='12' cy='12' r='10'/><circle cx='12' cy='12' r='1'/>",
    "check_circle": "<path d='M22 11.08V12a10 10 0 1 1-5.93-9.14'/><path d='m9 11 3 3L22 4'/>",
    "repeat": "<path d='m17 2 4 4-4 4'/><path d='M3 11v-1a4 4 0 0 1 4-4h14'/><path d='m7 22-4-4 4-4'/><path d='M21 13v1a4 4 0 0 1-4 4H3'/>",
    "share": "<path d='M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8'/><polyline points='16 6 12 2 8 6'/><line x1='12' x2='12' y1='2' y2='15'/>",
    "clock": "<circle cx='12' cy='12' r='10'/><polyline points='12 6 12 12 16 14'/>",
    "scale": "<path d='m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z'/><path d='m2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z'/><path d='M7 21h10'/><path d='M12 3v18'/><path d='M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2'/>",
    "images": "<path d='M18 22H4a2 2 0 0 1-2-2V6'/><path d='m22 13-1.296-1.296a2.41 2.41 0 0 0-3.408 0L11 18'/><circle cx='12' cy='8' r='2'/><rect width='16' height='16' x='6' y='2' rx='2'/>",
    "languages": "<path d='m5 8 6 6'/><path d='m4 14 6-6 2-3'/><path d='M2 5h12'/><path d='M7 2h1'/><path d='m22 22-5-10-5 10'/><path d='M14 18h6'/>",
    "sparkles": "<path d='M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z'/>",
    "link": "<path d='M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71'/><path d='M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71'/>",
    "book_open": "<path d='M12 7v14'/><path d='M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z'/>",
    "tv": "<rect width='20' height='15' x='2' y='7' rx='2' ry='2'/><polyline points='17 2 12 7 7 2'/>",
    "bookmark": "<path d='m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z'/>",
    "flame": "<path d='M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z'/>",
    "eye": "<path d='M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0'/><circle cx='12' cy='12' r='3'/>",
    "map_pin": "<path d='M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0'/><circle cx='12' cy='10' r='3'/>",
    "tag": "<path d='M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z'/><circle cx='7.5' cy='7.5' r='.5' fill='currentColor'/>",
    "smartphone": "<rect width='14' height='20' x='5' y='2' rx='2' ry='2'/><path d='M12 18h.01'/>",
    "danmaku": "<rect x='3' y='5' width='18' height='14' rx='3'/><path d='M7 10h4'/><path d='M14 10h3'/><path d='M7 14h3'/><path d='M13 14h4'/>",
    "bar_chart": "<line x1='18' x2='18' y1='20' y2='10'/><line x1='12' x2='12' y1='20' y2='4'/><line x1='6' x2='6' y1='20' y2='14'/>",
}

FILLED_UI_ICONS: dict[str, str] = {
    "bili_tv": BILI_TV_BODY,
}

# Brand-authentic marks in a 24x24 viewBox.
# Modes: "fill" (monochrome currentColor), "brand" (self-contained full-color vector badge/glyph).
PLATFORM_ICONS: dict[str, tuple[str, str]] = {
    "bilibili": ("fill", BILI_TV_BODY),
    "github": (
        "fill",
        "<path d='M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.8c-2.8.6-3.4-1.2-3.4-1.2-.5-1.1-1.1-1.4-1.1-1.4"
        "-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.4 1.1 3 .8.1-.6.3-1.1.6-1.3-2.2-.3-4.6-1.1-4.6-5"
        " 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 .9-.3 2.8 1a9.5 9.5 0 0 1 5 0c1.9-1.3 2.8-1 2.8-1"
        " .5 1.4.2 2.4.1 2.7.6.7 1 1.6 1 2.7 0 3.9-2.4 4.7-4.6 5 .4.3.7.9.7 1.9V21c0 .3.2.6.7.5A10 10 0 0 0 12 2Z'/>",
    ),
    "x_twitter": (
        "fill",
        "<path d='M18.2 3H21l-6.5 7.4L22 21h-5.9l-4.6-6-5.3 6H3.4l7-8L2.8 3H9l4.1 5.5L18.2 3Z'/>",
    ),
    "wechat": (
        "brand",
        "<path fill='#07C160' d='M9.4 3.5c-4.1 0-7.4 2.8-7.4 6.2 0 1.9 1.1 3.7 2.8 4.8l-.7 2.2 2.5-1.2"
        "c.9.2 1.8.4 2.8.4.3 0 .6 0 .9-.1-.2-.5-.3-1.1-.3-1.7 0-3 2.9-5.4 6.5-5.4.2 0 .4 0 .6 0"
        "C16.4 5.7 13.2 3.5 9.4 3.5Z'/>"
        "<circle cx='7.1' cy='8.3' r='0.95' fill='#FFFFFF'/>"
        "<circle cx='11.6' cy='8.3' r='0.95' fill='#FFFFFF'/>"
        "<path fill='#07C160' stroke='#FFFFFF' stroke-width='0.9' d='M16.5 9.6c-3.4 0-6.2 2.3-6.2 5.1"
        " 0 2.8 2.8 5.1 6.2 5.1.7 0 1.4-.1 2.1-.3l2 1-.6-1.9c1.4-.9 2.3-2.3 2.3-3.9 0-2.8-2.8-5.1-5.8-5.1Z'/>"
        "<circle cx='14.4' cy='13.9' r='0.85' fill='#FFFFFF'/>"
        "<circle cx='18.4' cy='13.9' r='0.85' fill='#FFFFFF'/>",
    ),
    "weibo": (
        "brand",
        "<path fill='#E6162D' d='M9.8 19.6c-4.3.4-8-1.5-8.3-4.3-.3-2.8 2.9-5.4 7.2-5.9 1.1-.1 1.7-.9 1-1.4"
        "-.7-.5-.6-1.7.7-2.4 1.5-.8 3.8-.7 4.6.4.4.5.2 1.1.9 1.2 2.4.4 3.9 1.9 3.6 4.1-.4 3.6-4.8 7.8-9.7 8.3Z'/>"
        "<ellipse cx='9.5' cy='15' rx='4.4' ry='3' fill='#FFFFFF'/>"
        "<circle cx='9.1' cy='15.1' r='1.7' fill='#18191C'/>"
        "<circle cx='8.4' cy='14.4' r='0.55' fill='#FFFFFF'/>"
        "<path fill='none' stroke='#FF8200' stroke-width='1.7' stroke-linecap='round' d='M15.8 6.4a4.2 4.2 0 0 1 3.7 4.2'/>"
        "<path fill='none' stroke='#FF8200' stroke-width='1.7' stroke-linecap='round' d='M16.4 3.5a7.2 7.2 0 0 1 6.1 7.1'/>",
    ),
    "xiaohongshu": (
        "brand",
        "<rect x='2' y='2' width='20' height='20' rx='5.5' fill='#FF2442'/>"
        "<rect x='7' y='5.5' width='10' height='13' rx='2' fill='none' stroke='#FFFFFF' stroke-width='1.8'/>"
        "<path fill='none' stroke='#FFFFFF' stroke-width='1.8' stroke-linecap='round' d='M10 9.5h4M10 13h2.6'/>",
    ),
    "coolapk": (
        "brand",
        "<rect x='2' y='2' width='20' height='20' rx='6' fill='#11AB60'/>"
        "<path fill='none' stroke='#FFFFFF' stroke-width='2.6' stroke-linecap='round' "
        "d='M15.6 8.8A4.8 4.8 0 1 0 15.6 15.2'/>"
        "<circle cx='16.4' cy='12' r='1.35' fill='#FFFFFF'/>",
    ),
    "xiaoheihe": (
        "brand",
        "<polygon points='12,2 21,7 21,17 12,22 3,17 3,7' fill='#181B20'/>"
        "<path fill='none' stroke='#FFFFFF' stroke-width='1.65' stroke-linejoin='round' "
        "d='M12 6.5 17 9.4v5.2L12 17.5 7 14.6V9.4L12 6.5Z'/>"
        "<path fill='none' stroke='#FFFFFF' stroke-width='1.5' d='M7 9.4 12 12.2l5-2.8M12 12.2v5.3'/>",
    ),
    "zhihu": (
        "brand",
        "<rect x='2' y='2' width='20' height='20' rx='5.5' fill='#056DE8'/>"
        "<text x='12' y='16.5' text-anchor='middle' fill='#FFFFFF' font-size='13' font-weight='700' "
        "font-family='PingFang SC, WenQuanYi Zen Hei, sans-serif'>知</text>",
    ),
    "douyin": (
        "brand",
        "<rect x='2' y='2' width='20' height='20' rx='5.5' fill='#111111'/>"
        "<path fill='#25F4EE' d='M13.3 5.5h1.9a3.5 3.5 0 0 0 3.2 3.1v2a5.4 5.4 0 0 1-3.2-1.1v4.7"
        "a4.2 4.2 0 1 1-4.2-4.2c.2 0 .5 0 .7.1v2.1a2.2 2.2 0 1 0 1.6 2.1V5.5Z'/>"
        "<path fill='#FE2C55' d='M14 6.2h1.9a3.5 3.5 0 0 0 3.2 3.1v2a5.4 5.4 0 0 1-3.2-1.1v4.7"
        "a4.2 4.2 0 1 1-4.2-4.2c.2 0 .5 0 .7.1v2.1a2.2 2.2 0 1 0 1.6 2.1V6.2Z' opacity='0.88'/>"
        "<path fill='#FFFFFF' d='M13.6 5.8h1.9a3.5 3.5 0 0 0 3.2 3.1v2a5.4 5.4 0 0 1-3.2-1.1v4.7"
        "a4.2 4.2 0 1 1-4.2-4.2c.2 0 .5 0 .7.1v2.1a2.2 2.2 0 1 0 1.6 2.1V5.8Z'/>",
    ),
    "nga": (
        "brand",
        "<rect x='2' y='2' width='20' height='20' rx='5.5' fill='#8C6239'/>"
        "<text x='12' y='15.6' text-anchor='middle' fill='#FFF8E6' font-size='8.2' font-weight='700' "
        "font-family='sans-serif' letter-spacing='-0.4'>NGA</text>",
    ),
    "tieba": (
        "brand",
        "<rect x='2' y='2' width='20' height='20' rx='5.5' fill='#2B73F3'/>"
        "<text x='12' y='16.5' text-anchor='middle' fill='#FFFFFF' font-size='13' font-weight='700' "
        "font-family='PingFang SC, WenQuanYi Zen Hei, sans-serif'>贴</text>",
    ),
    "douban": (
        "brand",
        "<rect x='2' y='2' width='20' height='20' rx='5.5' fill='#00B51D'/>"
        "<text x='12' y='16.5' text-anchor='middle' fill='#FFFFFF' font-size='13' font-weight='700' "
        "font-family='PingFang SC, WenQuanYi Zen Hei, sans-serif'>豆</text>",
    ),
}


def icon(name: str, size: int = 14) -> str:
    if name in FILLED_UI_ICONS:
        return (
            f"<svg class='lucide lucide-fill' viewBox='0 0 24 24' width='{size}' height='{size}' "
            f"fill='currentColor' aria-hidden='true'>{FILLED_UI_ICONS[name]}</svg>"
        )
    body = UI_ICONS.get(name, "")
    if not body:
        return ""
    return (
        f"<svg class='lucide' viewBox='0 0 24 24' width='{size}' height='{size}' "
        f"fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' "
        f"stroke-linejoin='round' aria-hidden='true'>{body}</svg>"
    )


def platform_icon(platform: str, size: int = 18) -> str:
    entry = PLATFORM_ICONS.get(platform)
    if not entry:
        return icon("link", size)
    mode, body = entry
    if mode in {"fill", "brand"}:
        return (
            f"<svg class='plat-svg' viewBox='0 0 24 24' width='{size}' height='{size}' "
            f"fill='currentColor' aria-hidden='true'>{body}</svg>"
        )
    return (
        f"<svg class='plat-svg' viewBox='0 0 24 24' width='{size}' height='{size}' "
        f"fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' "
        f"stroke-linejoin='round' aria-hidden='true'>{body}</svg>"
    )
