from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit

from maibot_sdk import Field, PluginConfigBase
from pydantic import field_validator, model_validator

from .ecosystem import ScopeConfig


def _expand_platforms(values):
    if not isinstance(values, list):
        return values
    expanded = []
    for item in values:
        if item == "forum":
            expanded.extend(["nga", "tieba", "douban"])
        elif isinstance(item, str) and item.strip():
            expanded.append(item.strip())
    return list(dict.fromkeys(expanded))


class ContentKinds(PluginConfigBase):
    """精细控制各平台具体识别哪些内容形态，例如裸 AV/BV 号、B 站官方 AI 视频总结与论坛楼层定位。"""

    __ui_label__ = "细分内容开关"
    __ui_icon__ = "sliders"
    __ui_order__ = 30

    bilibili_video: bool = Field(
        True,
        description="提取哔哩哔哩普通视频链接与分 P 信息。",
        json_schema_extra={"label": "B站视频链接"},
    )
    bilibili_bare_bv: bool = Field(
        True,
        description="识别消息里单独出现的 BV 号（不带完整网址）。",
        json_schema_extra={
            "label": "B站裸BV号",
            "hint": "关闭后只识别完整 B 站网址，减少普通聊天里提及 BV 号时的误触发。",
        },
    )
    bilibili_bare_av: bool = Field(
        True,
        description="识别消息里单独出现的 AV 号（例如 av170001）。",
        json_schema_extra={
            "label": "B站裸AV号",
            "hint": "关闭后只识别完整 B 站网址。",
        },
    )
    bilibili_cv: bool = Field(
        True,
        description="提取哔哩哔哩专栏文章链接与裸 CV 号。",
        json_schema_extra={"label": "B站专栏CV"},
    )
    bilibili_dynamic: bool = Field(
        True,
        description="提取哔哩哔哩动态与图文 opus 链接。",
        json_schema_extra={"label": "B站动态图文"},
    )
    bilibili_bangumi: bool = Field(
        True,
        description="提取哔哩哔哩番剧与剧集分享链接。",
        json_schema_extra={"label": "B站番剧页面"},
    )
    bilibili_ai_summary: bool = Field(
        True,
        description="提取 B 站视频时优先获取官方 AI 视频总结与章节要点。",
        json_schema_extra={
            "label": "B站AI视频总结",
            "hint": "部分视频需要登录态才能读取官方 AI 总结；取不到时会自动降级到字幕或简介。",
        },
    )
    bilibili_subtitle: bool = Field(
        True,
        description="官方 AI 总结不可用时，尝试获取视频自动或 CC 字幕。",
        json_schema_extra={"label": "B站字幕回退"},
    )
    github_repo: bool = Field(
        True,
        description="提取 GitHub 公开仓库简介、Star/协议信息与 README。",
        json_schema_extra={"label": "GitHub仓库"},
    )
    github_issue_pr: bool = Field(
        True,
        description="提取 GitHub Issue 与 Pull Request 的正文及状态。",
        json_schema_extra={"label": "Issue与PR"},
    )
    github_release: bool = Field(
        True,
        description="提取 GitHub Release 版本说明与发布信息。",
        json_schema_extra={"label": "Release发布"},
    )
    github_list: bool = Field(
        True,
        description="提取 Issues、PRs 或 Releases 列表页的近期概览。",
        json_schema_extra={"label": "GitHub列表页"},
    )
    github_floor: bool = Field(
        True,
        description="遇到带评论锚点的 Issue/PR 链接时只提取对应那一楼。",
        json_schema_extra={"label": "GitHub楼层"},
    )
    comments: bool = Field(
        True,
        description="提取帖子或视频下方的公开精选评论。",
        json_schema_extra={"label": "公开精选评论"},
    )
    quote_repost: bool = Field(
        True,
        description="提取微博与 X 的嵌套转发或引用原帖正文。",
        json_schema_extra={"label": "转发与引用帖"},
    )
    floor_anchor: bool = Field(
        True,
        description="遇到带楼层或评论定位参数的链接时，优先精准定位对应楼层。",
        json_schema_extra={"label": "论坛楼层锚点"},
    )


class Limits(PluginConfigBase):
    """控制同群去重、请求频率、故障熔断与本地磁盘缓存上限，防止刷屏与高频风控。"""

    __ui_label__ = "限流与缓存"
    __ui_icon__ = "shield"
    __ui_order__ = 50

    dedupe_seconds: int = Field(
        180,
        ge=0,
        le=3600,
        description="同一个群里发过的相同链接在多长时间内不再重复解析。",
        json_schema_extra={
            "label": "群内去重时间",
            "hint": "单位：秒（默认 180 秒 = 3 分钟）。BV/AV、微博桌面端与手机端链接会自动归一化去重。",
        },
    )
    cooldown_seconds: float = Field(
        5,
        ge=0,
        le=60,
        description="同一个 QQ 群连续触发自动发卡片的最小间隔时间。",
        json_schema_extra={
            "label": "自动发卡冷却",
            "hint": "单位：秒（默认 5 秒），防止群友连续甩链接时在群里刷屏。",
        },
    )
    interval_seconds: float = Field(
        1.5,
        ge=0,
        le=10,
        description="连续向同一内容平台发起抓取请求之间的最小等待间隔。",
        json_schema_extra={
            "label": "同平台请求间隔",
            "hint": "单位：秒（默认 1.5 秒），设太小容易触发平台频率限制。",
        },
    )
    circuit_seconds: int = Field(
        600,
        ge=10,
        le=7200,
        description="某个数据源连续失败三次后暂时跳过它的时间。",
        json_schema_extra={
            "label": "故障源冷却时间",
            "hint": "单位：秒（默认 600 秒 = 10 分钟），期间优先尝试排在后面的备用源。",
        },
    )
    max_links: int = Field(
        2,
        ge=1,
        le=5,
        description="同一条群消息里最多同时自动提取几个链接。",
        json_schema_extra={
            "label": "单条最多解析",
            "hint": "单位：个（默认 2 个），防止单条消息塞满大量链接拖慢群聊。",
        },
    )
    max_parallel: int = Field(
        4,
        ge=1,
        le=12,
        description="插件后台同时提取链接的最大并发任务数。",
        json_schema_extra={
            "label": "同时抓取并发",
            "hint": "单位：个（默认 4 个），一般保持默认即可。",
        },
    )
    timeout_seconds: int = Field(
        18,
        ge=4,
        le=60,
        description="包含排队等待在内的单次网络请求最长耗时上限。",
        json_schema_extra={
            "label": "单次网络预算",
            "hint": "单位：秒（默认 18 秒），若网络较慢可适当调大。",
        },
    )
    cache_minutes: int = Field(
        60,
        ge=1,
        le=1440,
        description="提取过的链接正文、卡片和媒体在本地磁盘缓存多久。",
        json_schema_extra={
            "label": "缓存保留时长",
            "hint": "单位：分钟（默认 60 分钟）。到期自动清理，也可在控制台手动清空。",
        },
    )
    cache_megabytes: int = Field(
        500,
        ge=5,
        le=4000,
        description="本地深读磁盘缓存允许占用的最大空间。",
        json_schema_extra={
            "label": "磁盘缓存上限",
            "hint": "单位：MB（默认 500 MB），超出上限按最久未使用自动淘汰。",
        },
    )


class ModelOptions(PluginConfigBase):
    """配置供麦麦对话模型阅读的长文概括阈值、翻页大小，以及纯图帖自动识图策略。"""

    __ui_label__ = "模型与识图"
    __ui_icon__ = "sparkles"
    __ui_order__ = 40

    summarize: bool = Field(
        True,
        description="提取给对话模型看的文章超过阈值时，先自动提炼要点再返回。",
        json_schema_extra={
            "label": "超长文自动总结",
            "hint": "关闭后会直接截断返回前段，模型仍可通过精读工具按页或关键词查看全文。",
        },
    )
    llm_summary_threshold: int = Field(
        2500,
        ge=200,
        le=12000,
        description="给对话模型阅读时，正文超过多少字触发自动提炼概括。",
        json_schema_extra={
            "label": "模型摘要阈值",
            "hint": "单位：字（默认 2500 字）。未超出该字数时把完整正文交给对话模型。",
        },
    )
    page_chars: int = Field(
        2500,
        ge=200,
        le=12000,
        description="对话模型逐页精读长文章时，每一页切分的字数大小。",
        json_schema_extra={
            "label": "精读每页字数",
            "hint": "单位：字（默认 2500 字）。",
        },
    )
    auto_image_grid: bool = Field(
        False,
        description="遇到几乎没字只有配图的帖子时，自动拼成九宫格调用识图模型理解图片内容。",
        json_schema_extra={
            "label": "纯图帖自动识图",
            "hint": "默认关闭以节省多模态额度；关闭时模型仍可按需主动查看指定编号的图片。",
        },
    )
    vision_model: str = Field(
        "",
        description="执行九宫格或单图精看时指定的模型任务名，留空使用宿主默认识图配置。",
        json_schema_extra={
            "label": "识图模型任务",
            "placeholder": "填写 model_config.toml 中的任务名（如 vlm）；留空用宿主默认",
            "hint": "一般留空即可，自动沿用宿主的图像识别任务。",
        },
    )


class BotOptions(PluginConfigBase):
    """决定群友直接甩一条链接或分享卡片到 QQ 群时，是否由机器人安静发一张排版好的解析图卡（不打扰聊天记忆）。"""

    __ui_label__ = "群聊解析卡片"
    __ui_icon__ = "image"
    __ui_order__ = 10

    enabled: bool = Field(
        False,
        description="在 QQ 群看到单纯发出来的链接、BV 号或分享卡时，安静回复一张排版图卡。",
        json_schema_extra={
            "label": "自动发解析卡片",
            "order": 1,
            "hint": "默认关闭，避免装完就刷群；开启后只响应单纯分享消息，不会打断正常聊天，也不写进麦麦对话记忆。",
        },
    )
    card_theme: Literal["platform", "minimal", "dark"] = Field(
        "platform",
        description="群聊渲染图卡使用的配色与排版风格。",
        json_schema_extra={
            "label": "卡片视觉风格",
            "order": 2,
            "enum_labels": {
                "platform": "platform（跟随平台专属风格，如 B 站粉 / GitHub 灰）",
                "minimal": "minimal（简洁纯白杂志风）",
                "dark": "dark（深色护眼模式）",
            },
            "hint": "默认 platform 会让不同平台有各自的辨识度。",
        },
    )
    layout: Literal["card_direct_attachments_forward", "all_direct", "all_forward"] = Field(
        "card_direct_attachments_forward",
        description="当卡片分页较多、附带多张原图或完整正文时如何发到群里。",
        json_schema_extra={
            "label": "长图发送方式",
            "order": 3,
            "enum_labels": {
                "card_direct_attachments_forward": "首张直发 + 余下合并转发（推荐：清爽不刷屏）",
                "all_direct": "all_direct（全部图片逐张直发）",
                "all_forward": "all_forward（全部打包进合并转发）",
            },
            "hint": "推荐默认方式：群友不用点开也能先看重点，后续页和高清配图折叠在一条转发里。",
        },
    )
    show_video_ai_summary: bool = Field(
        True,
        description="解析 B 站视频时，在群聊卡片里突出显示官方 AI 总结或字幕提炼要点。",
        json_schema_extra={
            "label": "展示B站AI要点",
            "order": 4,
            "hint": "取不到官方 AI 总结与字幕时，会自动只保留视频封面、时长与简介。",
        },
    )
    translate: bool = Field(
        False,
        description="遇到英文、日文等外语帖子或推文时，在群聊卡片里自动附上简体中文翻译。",
        json_schema_extra={
            "label": "外文自动译成中文",
            "order": 5,
            "hint": "若镜像源本身已带译文（如 FxTwitter），会直接复用而不多花模型额度。",
        },
    )
    enabled_platforms: list[str] = Field(
        default_factory=list,
        description="限定只对哪些平台自动发群聊卡片；留空则跟随已启用平台。",
        json_schema_extra={
            "label": "仅这些平台发卡片",
            "order": 6,
            "placeholder": "如 bilibili、github；留空表示所有已启用平台都发卡片",
            "hint": "未填在这里的平台依然可供麦麦对话工具主动读取，只是不在群里自动发卡片。",
        },
    )
    forward_full_text: bool = Field(
        True,
        description="长文章主卡片发出概括后，是否把完整正文长图一起放进合并转发。",
        json_schema_extra={
            "label": "折叠附带完整正文",
            "order": 7,
            "hint": "GitHub 仓库过长的 README 主页不会塞进转发，有需要的朋友点开转发即可看全文。",
        },
    )
    card_summary_threshold: int = Field(
        1000,
        ge=150,
        le=10000,
        description="正文超过多少字后，群聊主卡片改发精简概括而不是直接铺全文。",
        json_schema_extra={
            "label": "长文改发概括阈值",
            "order": 8,
            "hint": "单位：字（默认 1000 字）。超阈值后先用摘要作主卡，原文按需放进转发。",
        },
    )
    floor_summary_threshold: int = Field(
        600,
        ge=100,
        le=10000,
        description="论坛或 GitHub 单楼评论超过多少字后触发概括。",
        json_schema_extra={
            "label": "单楼层概括阈值",
            "order": 9,
            "hint": "单位：字（默认 600 字）。",
        },
    )
    max_pages: int = Field(
        12,
        ge=1,
        le=24,
        description="每份卡片最多渲染切分出几页长图。",
        json_schema_extra={
            "label": "单次最多分页数",
            "order": 10,
            "hint": "单位：页（默认 12 页），避免几万字长文渲染过久。",
        },
    )
    video: bool = Field(
        False,
        description="遇到包含 MP4 视频的动态时，是否下载并尝试以原生视频消息发到群里。",
        json_schema_extra={
            "label": "附带转发短视频",
            "order": 11,
            "hint": "默认关闭；开启后以原生视频段发出（不占群文件），下载或发送失败会回退封面图和原链接。",
        },
    )
    video_megabytes: int = Field(
        30,
        ge=1,
        le=50,
        description="开启附带发视频后，允许下载发送的最大文件体积。",
        json_schema_extra={
            "label": "视频体积上限",
            "order": 12,
            "depends_on": "video",
            "depends_value": True,
            "hint": "单位：MB（默认 30 MB），超出则回退封面与链接。",
        },
    )
    video_seconds: int = Field(
        180,
        ge=1,
        le=600,
        description="开启附带发视频后，允许发送的视频最长时长。",
        json_schema_extra={
            "label": "视频时长上限",
            "order": 13,
            "depends_on": "video",
            "depends_value": True,
            "hint": "单位：秒（默认 180 秒 = 3 分钟），超时长会回退封面与链接。",
        },
    )

    @field_validator("enabled_platforms", mode="before")
    @classmethod
    def normalize_bot_platforms(cls, value):
        return _expand_platforms(value)


class Sources(PluginConfigBase):
    """选择支持的网站平台、多源兜底顺位，以及可选的登录态环境变量或管理员私有解析侧车。"""

    __ui_label__ = "平台与镜像源"
    __ui_icon__ = "globe"
    __ui_order__ = 20

    enabled_platforms: list[str] = Field(
        default_factory=lambda: [
            "bilibili",
            "github",
            "xiaoheihe",
            "coolapk",
            "wechat",
            "x_twitter",
            "xiaohongshu",
            "weibo",
            "douyin",
            "zhihu",
            "nga",
            "tieba",
            "douban",
        ],
        description="允许识别和提取的内容平台代号列表；删掉某项即停用对应平台。",
        json_schema_extra={
            "label": "启用的平台",
            "placeholder": "保留需要的平台代号，如 bilibili、github、x_twitter",
            "hint": "支持：bilibili、github、xiaoheihe、coolapk、wechat、x_twitter、xiaohongshu、weibo、douyin、zhihu、nga、tieba、douban。",
        },
    )
    bilibili_sources: list[Literal["official", "vxbilibili", "external"]] = Field(
        default_factory=lambda: ["official", "vxbilibili", "external"],
        description="哔哩哔哩提取源尝试顺序，排在前面的失败后自动切换下一个。",
        json_schema_extra={
            "label": "B站提取源顺位",
            "enum_labels": {
                "official": "official（B站官方公开接口，支持 AI 总结与字幕）",
                "vxbilibili": "vxbilibili（VxBilibili 镜像兜底）",
                "external": "external（管理员配置的外部解析侧车）",
            },
            "hint": "建议保留 official 在第一位。",
        },
    )
    bilibili_sessdata_env: str = Field(
        "",
        description="可选：填写存放 B 站 Cookie SESSDATA 的环境变量名，仅发往官方 api.bilibili.com。",
        json_schema_extra={
            "label": "B站SESSDATA变量名",
            "placeholder": "填环境变量名（如 BILIBILI_SESSDATA），请勿直接填 Cookie 值",
            "hint": "用于获取需要登录态的官方 AI 视频总结与字幕；留空仍可提取视频详情、封面和部分免登录总结。",
        },
    )
    github_sources: list[str] = Field(
        default_factory=lambda: ["https://api.github.com"],
        description="GitHub REST API 基地址列表，按从上到下顺序尝试。",
        json_schema_extra={
            "label": "GitHub接口地址",
            "placeholder": "默认 https://api.github.com；如需备用镜像请填 https:// 地址",
            "hint": "仅读取公开仓库、Issue、PR 与 Release；私有仓库始终跳过。",
        },
    )
    github_token_env: str = Field(
        "",
        description="可选：填写存放 GitHub 令牌的环境变量名，仅用于提升公开 API 配额，私有仓库始终排除。",
        json_schema_extra={
            "label": "GitHub令牌变量名",
            "placeholder": "填环境变量名（如 GITHUB_TOKEN），请勿直接填密钥",
            "hint": "只随认证头发往 GitHub 官方 HTTPS 接口；第三方地址不附带令牌。",
        },
    )
    twitter_sources: list[Literal["fxtwitter", "vxtwitter", "external"]] = Field(
        default_factory=lambda: ["fxtwitter", "vxtwitter", "external"],
        description="X（原 Twitter）推文提取源尝试顺序。",
        json_schema_extra={
            "label": "X/推特提取顺位",
            "enum_labels": {
                "fxtwitter": "fxtwitter（FxTwitter 镜像，支持直接提供中文翻译）",
                "vxtwitter": "vxtwitter（VxTwitter 备用镜像）",
                "external": "external（管理员配置的外部解析侧车）",
            },
            "hint": "建议把 fxtwitter 放第一位。",
        },
    )
    coolapk_sources: list[Literal["coolapk1s", "external", "official"]] = Field(
        default_factory=lambda: ["coolapk1s", "external", "official"],
        description="酷安动态提取源尝试顺序。",
        json_schema_extra={
            "label": "酷安提取顺位",
            "enum_labels": {
                "coolapk1s": "coolapk1s（Coolapk1s 网页镜像）",
                "external": "external（管理员配置的外部解析侧车）",
                "official": "official（酷安官方页面直抓）",
            },
        },
    )
    zhihu_sources: list[Literal["official", "fxzhihu", "external"]] = Field(
        default_factory=lambda: ["official", "fxzhihu", "external"],
        description="知乎问答与专栏提取源尝试顺序。",
        json_schema_extra={
            "label": "知乎提取顺位",
            "enum_labels": {
                "official": "official（知乎官方公开页面）",
                "fxzhihu": "fxzhihu（FxZhihu 镜像兜底）",
                "external": "external（管理员配置的外部解析侧车）",
            },
        },
    )
    external_url: str = Field(
        "",
        description="可选：管理员自建的受信解析侧车接口地址，在官方与镜像受限时兜底。",
        json_schema_extra={
            "label": "外部侧车地址",
            "placeholder": "如 http://127.0.0.1:8787/extract；不需要请留空",
            "hint": "仅由管理员显式配置；切勿填入不信任的公开第三方地址。",
        },
    )
    external_token_env: str = Field(
        "",
        description="可选：调用自建解析侧车时附带的鉴权令牌环境变量名。",
        json_schema_extra={
            "label": "侧车密钥变量名",
            "placeholder": "填环境变量名（如 EXTRACT_SIDECAR_TOKEN）；留空不发送",
            "hint": "只填写环境变量名，避免密钥直接存进配置文件。",
        },
    )
    max_comments: int = Field(
        5,
        ge=0,
        le=10,
        description="每条帖子或视频最多采集多少条公开精选评论。",
        json_schema_extra={
            "label": "最多提取评论数",
            "hint": "单位：条（默认 5 条）；填 0 表示不采集评论。",
        },
    )
    max_media_items: int = Field(
        9,
        ge=0,
        le=15,
        description="每条帖子最多保留多少张配图或视频媒体。",
        json_schema_extra={
            "label": "最多提取媒体数",
            "hint": "单位：个（默认 9 个），避免多图长帖占用过多缓存空间。",
        },
    )
    allow_cv: bool = Field(
        True,
        description="旧版 B 站专栏开关兼容字段。",
        json_schema_extra={"label": "兼容专栏开关", "hidden": True},
    )

    @field_validator("enabled_platforms", mode="before")
    @classmethod
    def normalize_enabled_platforms(cls, value):
        return _expand_platforms(value)

    @field_validator("github_sources", "external_url")
    @classmethod
    def validate_endpoints(cls, value):
        entries = value if isinstance(value, list) else [value] if value else []
        for endpoint in entries:
            address = urlsplit(endpoint)
            if (
                address.scheme not in {"http", "https"}
                or not address.hostname
                or address.username is not None
                or address.query
                or address.fragment
            ):
                raise ValueError("端点须是无凭据、查询参数或锚点的 HTTP(S) 地址")
            if isinstance(value, list) and address.scheme != "https":
                raise ValueError("GitHub 备用源须使用 HTTPS")
        return value


class NetworkOptions(PluginConfigBase):
    """控制代理策略；部署环境有系统代理且需抓取 X / GitHub 等境外站点时，保持默认自动跟随即可。"""

    __ui_label__ = "网络与代理"
    __ui_icon__ = "wifi"
    __ui_order__ = 85

    proxy_mode: Literal["env", "direct", "proxy_url"] = Field(
        default="env",
        description="选择跟随系统/容器环境代理、直连不走代理，还是手动指定代理地址。",
        json_schema_extra={
            "label": "代理模式",
            "order": 1,
            "enum_labels": {
                "env": "env（跟随系统或容器代理，推荐）",
                "direct": "direct（直连不走代理）",
                "proxy_url": "proxy_url（手动指定 HTTP 代理）",
            },
            "hint": "如果宿主机或 Docker 已配 HTTP_PROXY / HTTPS_PROXY，保持默认 env 即可自动生效。",
        },
    )
    proxy_url: str = Field(
        default="",
        description="手动指定代理模式时使用的 HTTP(S) 代理地址。",
        json_schema_extra={
            "label": "代理地址",
            "order": 2,
            "depends_on": "proxy_mode",
            "depends_value": "proxy_url",
            "placeholder": "如 http://127.0.0.1:7890",
            "hint": "仅在选择 proxy_url 模式时生效。",
        },
    )

    @model_validator(mode="after")
    def validate_proxy(self):
        if self.proxy_mode == "proxy_url":
            proxy = urlsplit(self.proxy_url)
            if proxy.scheme not in {"http", "https"} or not proxy.hostname:
                raise ValueError("代理地址须使用 HTTP 或 HTTPS")
        return self


class PluginInfo(PluginConfigBase):
    config_version: str = Field(default="0.1.0", description="配置版本，由 Runner 管理")


class Config(PluginConfigBase):
    plugin: PluginInfo = Field(default_factory=PluginInfo)
    enabled: bool = Field(
        True,
        description="开启后，麦麦可按需读取群聊或私聊中支持的平台链接，并支持群聊静默卡片。",
        json_schema_extra={
            "label": "启用麦麦深读",
            "order": 1,
            "hint": "默认给对话模型提供精读工具；如希望群里甩链接自动出图卡，请打开下方「自动发解析卡片」。",
        },
    )
    show_advanced: bool = Field(
        False,
        description="展开平台与镜像源、细分内容开关、模型识图、限流缓存及网络代理等进阶选项。",
        json_schema_extra={
            "label": "显示高级设置",
            "order": 9,
            "hint": "新手日常使用默认即可；需要改镜像源顺序、配环境变量、开见闻联动或调整代理时再展开。",
        },
    )
    insights_enabled: bool = Field(
        False,
        description="授权后，把群里成功解析的公开分享连同分享者署名传给「麦麦见闻」用于日报整理。",
        json_schema_extra={
            "label": "联动麦麦见闻",
            "hint": "需同时在「麦麦见闻」开启接收群分享开关；跨群播报时会自动隐去来源群与分享者身份。",
        },
    )
    bot: BotOptions = Field(default_factory=BotOptions)
    sources: Sources = Field(default_factory=Sources)
    kinds: ContentKinds = Field(default_factory=ContentKinds)
    model: ModelOptions = Field(default_factory=ModelOptions)
    limits: Limits = Field(default_factory=Limits)
    network: NetworkOptions = Field(default_factory=NetworkOptions)
    scope: ScopeConfig = Field(default_factory=ScopeConfig, description="控制插件对哪些群聊或私聊生效")

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy(cls, values):
        if not isinstance(values, dict):
            return values
        prepared = dict(values)
        sources = prepared.get("sources")
        if isinstance(sources, dict):
            sources_copy = dict(sources)
            migrated_kinds = {}
            legacy_kinds = sources_copy.pop("kinds", None)
            if isinstance(legacy_kinds, dict):
                migrated_kinds.update(legacy_kinds)
            if sources_copy.get("allow_cv") is False and "bilibili_cv" not in migrated_kinds:
                migrated_kinds["bilibili_cv"] = False
            if migrated_kinds:
                current_kinds = prepared.get("kinds")
                if isinstance(current_kinds, dict):
                    merged = {**migrated_kinds, **current_kinds}
                elif current_kinds is None:
                    merged = migrated_kinds
                else:
                    merged = current_kinds
                prepared["kinds"] = merged
            prepared["sources"] = sources_copy
        return prepared


_BASIC_FIELDS = ["enabled", "show_advanced", "bot"]
for _name, _field in Config.model_fields.items():
    if _name not in _BASIC_FIELDS and _name != "plugin":
        _field.json_schema_extra = {
            **(_field.json_schema_extra or {}),
            "depends_on": "show_advanced",
            "depends_value": True,
        }
Config.model_rebuild(force=True)

for _model in list(globals().values()):
    if isinstance(_model, type) and issubclass(_model, PluginConfigBase):
        for _field_name, _field_info in _model.model_fields.items():
            _field_info.json_schema_extra = {
                "label": _field_info.description or _field_name,
                **(_field_info.json_schema_extra or {}),
            }
        _model.model_rebuild(force=True)
