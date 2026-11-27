# 麦麦深读

`zeyr.deep-extract` 是 MaiBot 1.4.8 / SDK 2.23.x 插件。模型可以提取公开链接的正文、元数据与媒体，也可按页、关键词或图片编号精读。QQ 群可选择以独立工具机器人模式发送卡片。

## 安装与配置

将插件目录放入 MaiBot 的 `plugins`，宿主按 Manifest 安装 Python 依赖。WebUI 提供分群设置、源连通检查和缓存清理。配置示例见 [config.toml.example](config.toml.example)。

| 配置 | 默认值与行为 |
| --- | --- |
| `bot.enabled` | 关闭。开启后拦截符合范围的纯链接、裸号和可识别的 QQ 分享卡。带讨论文字、命令、回复或 @ 的消息继续走聊天链路。 |
| `bot.enabled_platforms` | 留空跟随 `sources.enabled_platforms`；填写时仅指定平台自动发卡，其余平台仍可供模型工具调用。 |
| `bot.card_theme` | `platform`（各平台专属皮肤），可切换为 `minimal` 或 `dark`。 |
| `bot.show_video_ai_summary` | 开启。在 B 站视频卡片中展示官方 AI 视频要点或字幕提炼区块。 |
| `scope` | 默认允许普通群聊及私聊工具调用。BOT 自动回复限定 QQ 群。`groups`、`privates`、`users`、`exclude` 可复用 `mai-circle` 的 `@set:` 与 `@tag:`。 |
| `limits` | 同会话归一化去重 180 秒，触发冷却 5 秒，每条最多两条链接，同平台请求间隔 1.5 秒，连续三次源故障后暂停尝试 10 分钟。 |
| `model` | 超过 2500 字由 `utils` 生成概要，每页 2500 字。图像使用宿主 `vlm` 任务，可指定模型。纯图帖子自动识图默认关闭。 |
| `sources.kinds` | 可按平台子种类自由开关（裸 BV/AV、CV、动态、番剧、AI 总结、字幕、GitHub 仓库/Issue/Release/列表/单楼、热评、嵌套转发、楼层锚点）。 |
| `bot.translate` | 关闭。启用后仅处理卡片，短文显示双语，外语长文合并翻译与概括。 |
| `bot.layout` | 主卡首张直发，后续页、剩余图片与原文折叠为一次合并转发。可改为 `all_direct` 或 `all_forward`。 |
| `bot.video` | 关闭。启用后验证 MP4 容量和实际时长，默认 30 MB、180 秒。发送失败时回复封面和原链接。 |
| `insights_enabled` | 关闭。授权后可将群内成功解析的分享与署名传给麦麦见闻。 |

仓库和媒体缓存位于宿主 `runtime_dir/cache`，默认 TTL 60 分钟、上限 500 MB。网络请求使用公网 IP 校验与固定 TLS 服务器名，容器出现合成 DNS 时需要使用可解析到公网地址的 DNS。GitHub PAT 可通过 `github_token_env` 指定环境变量，认证仅用于 GitHub 官方 HTTPS 源，私人仓库直接拒绝；可选 B 站登录态可通过 `bilibili_sessdata_env` 指定环境变量，仅发往 `api.bilibili.com` 用于获取官方 AI 总结与字幕。小红书的 `xsec_token` 保留在上游请求中，对外输出和公开侧车请求会脱敏。配置受信侧车时，应仅授权其提取可公开分享的内容。

## 平台与降级

| 平台 | 提取策略 |
| --- | --- |
| 哔哩哔哩 | BV/AV 统一身份（分 P 独立缓存），支持 `b23.tv` 与 `bili2233.cn` 跳转后复用缓存。视频按「官方 AI 总结 → 自动/CC 字幕 → 简介/封面/热评」三级回退，并在 `metadata.transcript_source` 标注来源；CV、动态及番剧尝试页面正文，镜像提供页面和 OG 兜底。 |
| GitHub | 官方 REST API。仓库主页保留简介，超阈值的 README 在群里只发概要，正文可用模型工具精读。支持 Issue/PR（含 Merged 状态）、Release、列表和评论锚点。评论锚点核对所属 Issue/PR 后只输出该楼。 |
| X | FxTwitter、VxTwitter 按顺序尝试。复用源提供的译文，解析引用推文和媒体。 |
| 微信公众号 | 提取 `#js_content`，正文插图下载后内嵌。 |
| 酷安、小黑盒 | Coolapk1s 或官方页面，小黑盒 Web 分享与正文端点。仅得到 OG 描述时标记为部分结果。 |
| 小红书、微博、抖音、知乎 | 公开接口或页面数据。微博支持 `card.weibo.com` 头条文章、移动端长文和原博。小红书支持 `xhslink.com` 与 `xhslink.cn` 短链，与抖音一样尝试结构化页面数据。知乎支持 FxZhihu。遇到登录墙或验证页时可切换到受信侧车。 |
| NGA、贴吧、豆瓣 | 已拆分为独立平台开关。NGA 公开结构化响应及楼层锚点定位；贴吧与豆瓣提取文章/条目正文，锚点无匹配时返回不可用。 |

MaiBot 1.4.8 实码确认 `chat.receive.after_process` 发生在消息注册、归档和 Maisaka 路由之前。BOT 模式用 `chat.open_session` 核对实际发送会话，出站的 `storage_message` 与 `sync_to_maisaka_history` 均关闭。观察群静音依赖见闻公开 `is_observation_group` v1。使用缺少此 API 的见闻版本时，开启 BOT 模式前请在 `scope.exclude` 配置观察群。卡片优先使用 `render.html2png`，图片以内嵌数据传给渲染器。渲染失败时降级为文本和原生图片，视频走 SnowLuma 的原生 `video` 段。

## 扩展契约

- Planner 工具为 `extract_link(url_or_id)` 与 `inspect_extracted_doc(doc_id, page, keyword, image_mode, image_indices)`。图片编号从 1 开始，`grid` 总览，`detail` 每次最多精看三张。
- 插件通过 `zeyr.deep-extract.extract` v1 接收 `url` 参数并返回 `{schema_version, success, data, error, content}`。`data.text` 最多 30,000 字，适合 RSS 补全。接收方应保留自己的 URL、订阅时间与条目标识，提取失败时保留现有处理链。
- `mai-insights` 和外部解析侧车的契约见 [docs/integrations.md](docs/integrations.md)。

## 核验

```shell
python -m pip install '.[dev]'
ruff check .
ruff format --check .
pytest -q
pip-audit --strict --local
gitleaks git --redact --log-opts=--all .
```

GitHub、B 站与 FxTwitter 已使用 MaiBot 1.4.8 容器的真实公开样本进行提取验证。其他平台的上游可用性会随地区、登录状态和接口变动而变化。

参考 [MaiBot 插件开发](https://docs.maibot.chat/develop/plugin/)、[SDK 能力参考](https://docs.maibot.chat/develop/plugin/api-reference)、[GitHub REST API](https://docs.github.com/en/rest)、[FxEmbed](https://docs.fxtwitter.com/) 和 [FxZhihu](https://github.com/frostming/fxzhihu)。
