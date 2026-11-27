# 麦麦深读（deep-extract）

让麦麦真正读懂群里甩出来的各种链接和视频：覆盖哔哩哔哩、GitHub、X、微信公众号、酷安、小黑盒、小红书、微博、抖音、知乎、NGA、贴吧和豆瓣共 13 个平台；既能让对话模型直接阅读正文、评论和配图，也支持在 QQ 群里安静发一张排版好看的长图解析卡片。

![Version](https://img.shields.io/badge/version-0.1.0-brightgreen)
![MaiBot](https://img.shields.io/badge/MaiBot-1.4.8%2B-2f81f7)
![SDK](https://img.shields.io/badge/SDK-2.23.0-0e8a16)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776ab)
![Standalone](https://img.shields.io/badge/独立运行-支持-blue)
![License](https://img.shields.io/badge/License-MIT-lightgrey)

| 项目 | 说明 |
|---|---|
| 当前版本 | `0.1.0` |
| 兼容范围 | MaiBot `1.4.8+` / SDK `2.23.0` |
| 额外依赖 | `httpx`、`beautifulsoup4`、`pillow` |
| 问题反馈 | [GitHub Issues](https://github.com/ZeyrMe/deep-extract/issues) |

## 功能介绍

- **13 个主流平台开箱读取**：支持 B 站（视频 / BV / AV / CV 专栏 / 动态 / 番剧 / 短链）、GitHub（仓库主页 / README / Issue / PR / Release / 列表 / 单条评论楼层）、X（含引用推文与原生译文）、微信公众号、酷安、小黑盒、小红书、微博（含头条文章与转发原博）、抖音、知乎、NGA、贴吧、豆瓣。
- **B 站视频三级理解**：不仅能读标题和简介——遇到视频链接时优先拉取 B 站官方 AI 视频总结与章节要点，取不到时自动降级到视频字幕提炼，最后才回退到简介、封面和热评。
- **QQ 群安静发图卡（可选）**：群友直接甩一条链接、小程序分享卡或裸 BV 号时，安静吐出一张带平台专属皮肤的长图卡片，不刷屏、不打断群友聊天，也不污染麦麦自己的对话记忆。多页和高清原图默认折叠进一条合并转发。
- **长文交给模型也不爆上下文**：文章太长时先自动提炼摘要和大纲；麦麦需要深究细节时，还能用翻页和关键词搜索精读工具一页页查，或者把多图拼成九宫格看清配图。
- **多源兜底与网络安全**：X / 知乎 / 酷安 / B 站支持多镜像源按顺序切换与连续失败熔断；遵循系统或容器代理（默认自动跟随），并强制拦截内网地址、非公开 GitHub 仓库与 HTTPS 降级跳转。

## 效果示例

- **群友甩来一个 B 站视频或 BV 号**：模型能直接读出 AI 视频要点、分 P 标题与热评；开启群聊解析卡片后，群里还会安静发出一张带封面、时长角标和「B 站 AI 视频要点」框的粉色 B 站风长图。
- **群友丢了一个 GitHub PR 或仓库链接**：群聊卡片会带出语言/Star 徽章或 `Merged` 状态胶囊；超长的仓库 README 只在卡片里展示简介和重点概括，原文保留给模型精读，不把几万字长图糊满屏幕。
- **群友顺手转了一篇外语推文或长文**：开启外文自动翻译后，主卡会附上简体中文译文；遇到楼层锚点（如 GitHub 单条评论、NGA/贴吧楼层）会精准只提取那一楼。

## 如何使用

1. **安装插件**（通过插件市场安装会自动装好依赖；手动克隆请确认宿主 Python 环境已装 `httpx`、`beautifulsoup4` 和 `pillow`）：
   ```bash
   cd /path/to/MaiBot/plugins
   git clone https://github.com/ZeyrMe/deep-extract.git
   ```
2. **开箱或开启群聊发卡**：
   - 默认装好后，麦麦对话模型已经能主动调用工具读链接；
   - 如果希望群友在 QQ 群甩链接时**自动在群里发解析图卡**，进入插件 WebUI 设置，打开第一项 **「群聊解析卡片 → 自动发解析卡片」** 即可。
3. **检查网络与源连通性**：在插件设置页顶部的控制台，点击 **「一键平台源连通检查」**，一眼看到各平台和镜像源在当前网络下是否通畅。

## 使用前注意

- **为什么默认关闭群里自动发卡片**：为了防止刚装上插件就在每个活跃群里乱回消息，默认让 `自动发解析卡片` 保持关闭，仅当对话需要时由麦麦主动读链接；确认效果和生效范围后打开开关即可。此外，只有**纯链接、裸号或分享卡**会触发静默图卡——如果群友发链接时还顺带说了话、加了命令前缀（`/`、`!`）、引用回复或 `@` 了谁，就会正常走聊天回复链路，不会强行截断。
- **代理与海外站点访问**：默认开启 `代理模式 = env`（跟随系统或 Docker 的 `HTTP_PROXY` / `HTTPS_PROXY` 环境变量），需要访问 X、GitHub 等境外源时配好环境代理或切换 `proxy_url` 即可，无需改代码。
- **B 站官方 AI 视频总结与登录态**：公开免登录能拿到的总结会直接读取；若希望稳定读取需要登录态的视频 AI 总结或 CC 字幕，可在宿主机环境变量中填入自己的 `SESSDATA`，然后在高级设置「B站SESSDATA变量名」填上该环境变量名（**不要**直接把 Cookie 值贴进配置文件）。插件承诺仅把该 Cookie 发往官方 `api.bilibili.com`。
- **关于私密内容与见闻观察群**：GitHub 私有仓库始终直接拒绝读取；如果同时安装了「麦麦见闻」并配置了观察群，插件会自动查见闻接口并在观察群保持静默，不发解析卡片；开启「联动麦麦见闻」后，群里分享的内容可在见闻日报中被自然提及。

<details>
<summary>config.toml 配置示例</summary>

```toml
# 精简常用示例；完整默认值见同目录 config.toml.example
enabled = true
show_advanced = false

[bot]
enabled = true
card_theme = "platform"
layout = "card_direct_attachments_forward"
show_video_ai_summary = true
translate = false

[network]
proxy_mode = "env"
```

</details>

## 配置说明

插件 WebUI 采用分级界面：**日常使用时默认只露出最核心的总开关和「群聊解析卡片」**；需要自定义镜像源顺位、细分内容开关、模型阈值、限流缓存、网络代理或生效群名单时，打开 **「显示高级设置」** 即可全部展开。

| 分组 | 说明 |
|---|---|
| **基础与群聊解析卡片** | 控制总开关、是否在 QQ 群自动发卡片、`platform / minimal / dark` 卡片皮肤、发送方式（首张直发 + 合并转发 / 全直发 / 全转发）、B 站 AI 要点展示、外文翻译、长文阈值与可选视频转发 |
| **平台与镜像源** | 启用或停用 13 个平台；调整 B 站 / GitHub / X / 酷安 / 知乎 的多源切换顺序；配置 `bilibili_sessdata_env`、`github_token_env` 或管理员私有侧车 `external_url` |
| **细分内容开关** | 按需开关裸 BV/AV 号、B 站专栏 CV、动态、番剧、官方 AI 总结、字幕回退，以及 GitHub 仓库/Issue/PR/Release/列表/单楼、热评、嵌套转发与楼层锚点 |
| **模型与识图** | 设置长文章交给对话模型前触发概括的字数阈值、精读分页大小，以及纯图帖是否自动九宫格识图 |
| **限流与缓存** | 调整同群去重时间、冷却秒数、同平台请求间隔、故障源熔断时间、磁盘缓存保留时长（默认 60 分钟）与容量上限（默认 500 MB） |
| **网络与代理** | 支持 `env`（跟随系统代理，推荐）、`direct`（直连）或 `proxy_url`（手动指定 HTTP 代理） |
| **生效范围** | 控制对哪些 QQ 群或私聊生效，支持纯数字群号与 `mai-circle` 的 `@set:` / `@tag:` 公共名单 |

## 支持的平台与解析策略

| 平台 | 提取策略 |
|---|---|
| **哔哩哔哩** | BV/AV 统一去重与分 P 独立缓存，支持 `b23.tv` / `bili2233.cn` 短链；视频按「官方 AI 总结 → 字幕提炼 → 简介/封面/热评」三级回退，支持专栏 CV、动态 opus 与番剧 |
| **GitHub** | 官方 REST API，私有仓库一律跳过；仓库主页自动过滤无关徽章并保留简介与精简概括，支持 Issue/PR（含 `Merged` 状态）、Release、列表与单条评论楼层锚点 |
| **X（Twitter）** | 按 `fxtwitter → vxtwitter → 外部侧车` 依次切换；自动识别引用推文、配图与自带中文译文 |
| **微信公众号** | 提取 `#js_content` 正文与行内插图并转为静态内嵌图片展示 |
| **酷安 / 小黑盒** | Coolapk1s 与官网双源切换，小黑盒识别文章与分享链路，信息不全时自动标注部分结果 |
| **小红书 / 微博 / 抖音 / 知乎** | 读取公开页面结构化数据；微博兼容 `card.weibo.com` 头条文章、移动端长文与转发原博；小红书支持短链解析并对公开输出脱敏；知乎支持官方页与 `FxZhihu` 镜像兜底 |
| **NGA / 贴吧 / 豆瓣** | 拆分为独立平台开关，支持小组话题、书影音条目、贴吧与 NGA 结构化正文及指定楼层定位 |

## 命令与工具

| 类别 | 名称 | 说明 |
|---|---|---|
| 对话工具 | `extract_link(url_or_id)` | 读取支持的链接或 BV/AV/CV，返回结构化正文、元数据、图片编号与热评；超长文自动附带摘要、大纲和文档编号 |
| 对话工具 | `inspect_extracted_doc(...)` | 按页码、关键词搜索或图片编号（`grid` 九宫格总览 / `detail` 精看单图）深入阅读已提取的长文档 |
| 联动 API | `zeyr.deep-extract.extract` (v1) | 供 `mai-insights` 等插件提取原文、标题、作者与公开媒体链接 |
| WebUI 控件 | `一键平台源连通检查` / `清空深读磁盘缓存` / `刷新公共集合缓存` | 测试各平台与镜像在当前网络下的可用性，查看缓存体积并一键清理 |

<details>
<summary>开发与自检</summary>

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r .github/requirements-ci.txt
.venv/bin/python scripts/check.py
```

其他契约参考：[跨插件与侧车契约（docs/integrations.md）](./docs/integrations.md)。

</details>

## 联动与同系列插件

本插件可单独安装使用；搭配同系列插件时会自动联动：

- **搭配 `mai-insights`（麦麦见闻）**：开启「联动麦麦见闻」后，群里成功解析的分享与署名会自动同步给见闻用于观察群日报和群总结；在跨群播报时自动隐去原群和分享者身份。见闻抓取 RSS 时也可优先借用深读补齐原文。
- **搭配 `mai-circle`（群关系）**：生效范围支持直接填写 `@set:集合名` 与 `@tag:标签名` 复用公共名单。

同系列插件：

- [麦设（麦麦人设扩展）](https://github.com/ZeyrMe/mai-profile) — 分栏/正文双模式人设与追问松口控制
- [群关系（麦麦人物标识与好感度）](https://github.com/ZeyrMe/mai-circle) — 人物标签、动态好感度与公共集合
- [麦记（麦麦日历与待办提醒）](https://github.com/ZeyrMe/mai-calendar) — 节假日调休自动同步、农历节气与待办提醒
- [更好的麦麦联网搜索](https://github.com/ZeyrMe/better-search) — 免配置开箱可用的多源联网搜索与正文抓取
- [麦麦深读（链接提取与卡片）](https://github.com/ZeyrMe/deep-extract) — 13 个主流平台链接解析、B 站视频 AI 总结与群聊长图卡片
- [麦麦见闻（资讯订阅与群聊总结）](https://github.com/ZeyrMe/mai-insights) — RSS 与观察群订阅、空闲分享与客观总结
- [麦的一天（麦麦生活日程）](https://github.com/ZeyrMe/mai-day) — 日常作息模板、夜间安静与睡醒消息回顾
