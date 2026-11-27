from __future__ import annotations

import html

from ..models import ContentBlock, NormalizedDoc


def card(doc: NormalizedDoc, blocks: list[ContentBlock], page: int, total: int, summary: str = "") -> str:
    content = []
    for block in blocks:
        if block.kind == "image":
            content.append(f'<img src="{html.escape(block.url, quote=True)}" alt="{html.escape(block.alt)}">')
        else:
            content.append(f"<p>{html.escape(block.text).replace(chr(10), '<br>')}</p>")
    return f"""<html><meta charset='utf-8'><style>
body{{font:20px sans-serif;line-height:1.65;background:#f7f3ed;color:#1f2937;padding:36px;max-width:920px}}
h1{{font-size:32px;margin:0 0 8px}} .meta{{color:#6b7280;font-size:15px}} img{{display:block;max-width:100%;max-height:900px;margin:18px auto;border-radius:8px}} footer{{color:#9ca3af;text-align:right;border-top:1px solid #ddd;padding-top:8px}}
</style><h1>{html.escape(doc.title or "深读")}</h1><div class='meta'>{html.escape(doc.platform)} · {html.escape(doc.author)}</div>
{f"<aside>{html.escape(summary)}</aside>" if summary else ""}{"".join(content)}<footer>{page} / {total}</footer></html>"""
