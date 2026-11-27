from __future__ import annotations

import base64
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
    "forum": "论坛",
}
COLORS = {
    "bilibili": "#007b9d",
    "github": "#5140a0",
    "coolapk": "#197a49",
    "xiaohongshu": "#b92e4b",
    "wechat": "#187a56",
    "weibo": "#a95219",
    "x_twitter": "#253243",
}
COUNTS = {
    "stars": "Star",
    "forks": "Fork",
    "view": "播放",
    "likes": "赞",
    "like": "赞",
    "coin": "投币",
    "favorite": "收藏",
    "replies": "评论",
    "retweets": "转发",
    "language": "语言",
    "license": "协议",
    "updated_at": "更新",
    "duration": "时长",
}


def card(doc, blocks, number, total, variant, *, truncated=False):
    label = LABELS.get(doc.platform, doc.platform)
    accent = COLORS.get(doc.platform, "#345e70")
    byline = " · ".join(filter(None, [doc.author, doc.published_at, "指定楼层" if doc.floor_target else ""]))
    metrics = " ".join(
        f"<span>{label} {escape(str(doc.metadata[key]))}</span>"
        for key, label in COUNTS.items()
        if doc.metadata.get(key) is not None and doc.metadata.get(key) != ""
    )
    content = []
    for block in blocks:
        if block.image:
            encoded = base64.b64encode(block.image).decode()
            content.append(f'<img src="data:image/jpeg;base64,{encoded}" alt="">')
        else:
            content.append(f"<p>{escape(block.text)}</p>")
    if truncated:
        content.append("<p class='meta'>已达到卡片页数上限，完整内容见原链接。</p>")
    title = escape(doc.title or label)
    return f"""<!doctype html><html lang='zh-CN'><meta charset='utf-8'><style>
* {{box-sizing:border-box}} body {{margin:0;padding:22px;background:#ece8df;color:#202832;font:22px/1.58 sans-serif}}
main {{background:#fffdf8;border-radius:18px;border-top:7px solid {accent};padding:30px 37px 22px;overflow-wrap:anywhere}}
.label {{color:{accent};font-size:16px;font-weight:700}} h1 {{font-size:30px;line-height:1.3;margin:6px 0 12px}}
.meta {{color:#515e68;font-size:16px}} aside {{display:flex;flex-wrap:wrap;gap:5px 16px;margin:10px 0}}
p {{margin:14px 0;white-space:pre-wrap}} img {{display:block;max-width:100%;max-height:900px;object-fit:contain;margin:14px auto}}
footer {{border-top:1px solid #d6d3c9;padding-top:9px;margin-top:18px;display:flex;justify-content:space-between;color:#515e68;font-size:15px}}
</style><main><div class='label'>{escape(label)}</div><h1>{title}</h1><div class='meta'>{escape(byline)}</div>
<aside class='meta'>{metrics}</aside>{"".join(content)}<footer><span>{escape(variant)}</span><span>{number} / {total}</span></footer></main></html>"""
