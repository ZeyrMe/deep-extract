from __future__ import annotations


async def summarize(plugin, doc, threshold: int, *, translate=False):
    if len(doc.text) <= threshold:
        return doc.text
    instruction = "用中文概括正文，保留事实、数字和结论，输出 5-8 条要点。"
    if translate:
        instruction += "正文可能是外语，直接翻译并概括，不要先输出全文。"
    result = await plugin.ctx.llm.generate(
        [{"role": "system", "content": instruction}, {"role": "user", "content": doc.text[:30000]}],
        max_tokens=1600,
    )
    return str(result.get("response") or doc.text[:threshold])
