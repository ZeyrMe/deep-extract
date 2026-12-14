# 软联动 v1

## 麦麦见闻

深读启用 `insights_enabled` 后探测 `zeyr.mai-insights.ingest_shared_link` v1，存在时调用，缺失时跳过。无论群链接是否被静默拦截，解析成功后使用入站消息的真实发送者和群号归因。插件在自己的去重窗口内减少重复投递。

```json
{
  "origin_kind": "group_shared_link",
  "source_group": "qq:group:123456",
  "shared_by": {"user_id": "456789", "nickname": "阿明"},
  "origin_platform": "coolapk",
  "author": "原作者",
  "title": "帖子标题",
  "summary": "提取正文的概要或预览",
  "url": "https://www.coolapk.com/feed/123456",
  "shared_at": "2026-11-27T08:30:00+00:00"
}
```

接收方按来源、目标群配置和观察权限收录。日报使用分享者、来源群和原作者三个独立字段。同群主动见闻用归一化 URL 排除回流。跨群输出应采用现有观察群脱敏口径。RSS 处理可先探测并调用 `zeyr.deep-extract.extract` v1，读取成功响应的 `data.text`，失败时执行现有提取逻辑。

麦麦见闻已内置接收接口和 RSS 调用方。按需开启 `ingest_shared_links` 与 `enrich_with_deep_extract`，两个开关默认关闭。深读只为暂时的传输故障、宿主过载或超时排队。接口尚未注册时跳过新分享，已有记录继续退避，避免插件并行启动时丢失待发内容。见闻明确拒绝时立即移除记录。队列最多 512 条，每轮处理最多 20 条到期记录，每条最多重试 8 次，保留 24 小时。

## 普通网页

`search_fallback` 默认开启。深读将未识别平台的公开 URL 交给 `zeyr.better-search.fetch` v1，按 `next_offset` 读取后续正文，最多读取 20 页、合计 20 万字符。已知平台的禁用选项和失败结果始终保留。见闻通过 `extract(url, allow_search=false)` 查询平台内容，普通网页仍由见闻的 `enrich_with_search` 独立控制。

## 私有解析侧车

在 `[sources]` 填 `external_url` 和可选的 `external_token_env` 后，对侧车发送 JSON POST。端点由管理员配置，拒绝重定向。侧车仅接收公开化后的 URL、平台和楼层锚点。可在可配置源队列中调整 `external` 顺序。

```json
{
  "schema_version": 1,
  "platform": "zhihu",
  "url": "https://www.zhihu.com/question/586886503/answer/2922442098",
  "floor_target": ""
}
```

成功返回 `{"schema_version":1,"success":true,"data":{…}}`。`data` 可含 `title`、`author`、`published_at`、`text`、`metadata`、`is_list`、`media`、`blocks`、`comments` 和 `floor_target`。媒体形状为 `{"url":"https://…","kind":"image","alt":"…"}`，正文块为 `{"kind":"text","text":"…"}` 或引用 `media` 中图片 URL 的 `image` 块，评论包含 `author` 和 `text`。指定楼层时，侧车须返回同一 `floor_target` 及该楼正文。深读会限制响应体、字段大小和数量，并单独校验媒体 URL。
