from __future__ import annotations

UI_ICONS: dict[str, str] = {
    "play": "<polygon points='6 3 20 12 6 21 6 3'/>",
    "message_square": "<path d='M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z'/>",
    "heart": "<path d='M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z'/>",
    "thumbs_up": "<path d='M7 10v12'/><path d='M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z'/>",
    "coins": "<circle cx='8' cy='8' r='6'/><path d='M18.09 10.37A6 6 0 1 1 10.34 18'/><path d='M7 6h1v4'/><path d='m16.71 13.88.7.71-2.82 2.82'/>",
    "star": "<polygon points='12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2'/>",
    "git_fork": "<circle cx='12' cy='18' r='3'/><circle cx='6' cy='6' r='3'/><circle cx='18' cy='6' r='3'/><path d='M18 9v2c0 .6-.4 1-1 1H7c-.6 0-1-.4-1-1V9'/><path d='M12 12v3'/>",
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
}

PLATFORM_ICONS: dict[str, tuple[str, str]] = {
    "bilibili": (
        "fill",
        "<path d='M7.2 3.3 9.5 6h5l2.3-2.7a.9.9 0 1 1 1.4 1.2L16.9 6H19a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3V9a3 3 0 0 1 3-3h2.1L5.8 4.5a.9.9 0 1 1 1.4-1.2ZM5 8a1 1 0 0 0-1 1v8a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1V9a1 1 0 0 0-1-1H5Zm3.5 3.5a1 1 0 0 1 1 1v2a1 1 0 1 1-2 0v-2a1 1 0 0 1 1-1Zm7 0a1 1 0 0 1 1 1v2a1 1 0 1 1-2 0v-2a1 1 0 0 1 1-1Z'/>",
    ),
    "github": (
        "fill",
        "<path d='M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.8c-2.8.6-3.4-1.2-3.4-1.2-.5-1.1-1.1-1.4-1.1-1.4-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.4 1.1 3 .8.1-.6.3-1.1.6-1.3-2.2-.3-4.6-1.1-4.6-5 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 .9-.3 2.8 1a9.5 9.5 0 0 1 5 0c1.9-1.3 2.8-1 2.8-1 .5 1.4.2 2.4.1 2.7.6.7 1 1.6 1 2.7 0 3.9-2.4 4.7-4.6 5 .4.3.7.9.7 1.9V21c0 .3.2.6.7.5A10 10 0 0 0 12 2Z'/>",
    ),
    "x_twitter": (
        "fill",
        "<path d='M18.2 3H21l-6.5 7.4L22 21h-5.9l-4.6-6-5.3 6H3.4l7-8L2.8 3H9l4.1 5.5L18.2 3Z'/>",
    ),
    "xiaohongshu": (
        "stroke",
        "<rect x='3' y='4' width='18' height='16' rx='4'/><path d='M8 9.5h8'/><path d='M8 14.5h5'/><path d='M16 14.5h.01'/>",
    ),
    "coolapk": (
        "stroke",
        "<rect x='3' y='3' width='18' height='18' rx='5'/><path d='M15 9.5a4 4 0 1 0 0 5'/>",
    ),
    "xiaoheihe": (
        "stroke",
        "<polygon points='12 2 20 7 20 17 12 22 4 17 4 7 12 2'/><rect x='9' y='9' width='6' height='6' rx='1'/>",
    ),
    "wechat": (
        "stroke",
        "<path d='M7.9 20A9 9 0 1 0 4 16.1L2 22Z'/><path d='M8 10h8'/><path d='M8 14h5'/>",
    ),
    "zhihu": (
        "stroke",
        "<path d='M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H19a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H6.5a1 1 0 0 1 0-5H20'/><path d='M8 7h6'/><path d='M8 11h4'/>",
    ),
    "weibo": (
        "stroke",
        "<path d='M12 20h9'/><circle cx='9' cy='14' r='6'/><path d='M16 4a4 4 0 0 1 4 4'/><path d='M15 7a2 2 0 0 1 2 2'/>",
    ),
    "douyin": (
        "stroke",
        "<path d='M9 18V5l12-2v13'/><circle cx='6' cy='18' r='3'/><circle cx='18' cy='16' r='3'/>",
    ),
    "nga": (
        "stroke",
        "<path d='M12 3 4 7v6c0 5 3.5 7.5 8 9 4.5-1.5 8-4 8-9V7l-8-4Z'/><path d='M9 15V9l6 6V9'/>",
    ),
    "tieba": (
        "stroke",
        "<circle cx='12' cy='12' r='9'/><path d='M9 10h.01'/><path d='M15 10h.01'/><path d='M8 15c1.2 1.2 2.6 1.8 4 1.8s2.8-.6 4-1.8'/>",
    ),
    "douban": (
        "stroke",
        "<path d='M4 5h16'/><rect x='6' y='8' width='12' height='6' rx='1.5'/><path d='M4 19h16'/><path d='m9 14-1 5'/><path d='m15 14 1 5'/>",
    ),
}


def icon(name: str, size: int = 14) -> str:
    body = UI_ICONS.get(name, "")
    if not body:
        return ""
    return (
        f"<svg class='lucide' viewBox='0 0 24 24' width='{size}' height='{size}' "
        f"fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' "
        f"stroke-linejoin='round' aria-hidden='true'>{body}</svg>"
    )


def platform_icon(platform: str, size: int = 16) -> str:
    entry = PLATFORM_ICONS.get(platform)
    if not entry:
        return icon("link", size)
    mode, body = entry
    if mode == "fill":
        return (
            f"<svg class='plat-svg' viewBox='0 0 24 24' width='{size}' height='{size}' "
            f"fill='currentColor' aria-hidden='true'>{body}</svg>"
        )
    return (
        f"<svg class='plat-svg' viewBox='0 0 24 24' width='{size}' height='{size}' "
        f"fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' "
        f"stroke-linejoin='round' aria-hidden='true'>{body}</svg>"
    )
