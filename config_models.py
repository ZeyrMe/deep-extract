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
    """控制各平台具体解析哪些类型的内容（如独立 BV 号、AI 视频要点或评论区）。"""

    __ui_label__ = "内容识别范围"
    __ui_icon__ = "sliders"
    __ui_order__ = 30

    bilibili_video: bool = Field(
        True,
        description="识别并解析 B 站视频链接与分 P 信息。",
        json_schema_extra={"label": "B站视频链接"},
    )
    bilibili_bare_bv: bool = Field(
        True,
        description="识别聊天里单独提到的 BV 号（不带完整链接）。",
        json_schema_extra={
            "label": "B站裸BV号",
            "hint": "关闭后只识别完整 B 站网址，减少闲聊提到 BV 号时的误触发。",
        },
    )
    bilibili_bare_av: bool = Field(
        True,
        description="识别聊天里单独提到的 AV 号。",
        json_schema_extra={"label": "B站裸AV号", "hidden": True},
    )
    bilibili_cv: bool = Field(
        True,
        description="识别并解析 B 站专栏文章。",
        json_schema_extra={"label": "B站专栏文章"},
    )
    bilibili_dynamic: bool = Field(
        True,
        description="识别并解析 B 站动态与图文内容。",
        json_schema_extra={"label": "B站动态图文"},
    )
    bilibili_bangumi: bool = Field(
        True,
        description="识别并解析 B 站番剧和剧集分享。",
        json_schema_extra={"label": "B站番剧页面"},
    )
    bilibili_ai_summary: bool = Field(
        True,
        description="解析 B 站视频时优先读取官方 AI 视频要点。",
        json_schema_extra={
            "label": "B站AI视频总结",
            "hint": "部分视频需要登录 Cookie 才能拿到官方 AI 要点，拿不到会自动退回字幕或简介。",
        },
    )
    bilibili_subtitle: bool = Field(
        True,
        description="拿不到官方 AI 总结时，尝试读取视频字幕。",
        json_schema_extra={"label": "B站字幕补充"},
    )
    github_repo: bool = Field(
        True,
        description="解析 GitHub 公开仓库简介、Star 数与说明文档。",
        json_schema_extra={"label": "GitHub仓库"},
    )
    github_issue_pr: bool = Field(
        True,
        description="解析 GitHub 议题（Issue）与合并请求（PR）。",
        json_schema_extra={"label": "Issue与PR"},
    )
    github_release: bool = Field(
        True,
        description="解析 GitHub 版本发布说明。",
        json_schema_extra={"label": "Release发布"},
    )
    github_list: bool = Field(
        True,
        description="解析 GitHub 列表页概览。",
        json_schema_extra={"label": "GitHub列表页", "hidden": True},
    )
    github_floor: bool = Field(
        True,
        description="带评论锚点的 Issue/PR 只读对应那一楼。",
        json_schema_extra={"label": "GitHub楼层", "hidden": True},
    )
    comments: bool = Field(
        True,
        description="附带提取帖子或视频下方的公开精选评论。",
        json_schema_extra={"label": "公开精选评论"},
    )
    quote_repost: bool = Field(
        True,
        description="提取微博与 X 里被转发或引用的原帖正文。",
        json_schema_extra={"label": "转发与引用帖"},
    )
    floor_anchor: bool = Field(
        True,
        description="带楼层定位参数时精准定位对应楼层。",
        json_schema_extra={"label": "论坛楼层锚点", "hidden": True},
    )


class Limits(PluginConfigBase):
    """控制同群防刷屏冷却和本地缓存保留时长。"""

    __ui_label__ = "防刷屏与缓存"
    __ui_icon__ = "shield"
    __ui_order__ = 50

    dedupe_seconds: int = Field(
        180,
        ge=0,
        le=3600,
        description="同一个群里成功发送相同内容后，多久内不再重复发卡片。",
        json_schema_extra={
            "label": "同内容去重时间",
            "hint": "单位：秒（默认 180 秒 = 3 分钟）。官网、镜像与已解析短链按内容键去重；失败可重试。",
        },
    )
    cooldown_seconds: float = Field(
        5,
        ge=0,
        le=60,
        description="同一个群连续触发自动发卡片的最短间隔。",
        json_schema_extra={
            "label": "群内发卡冷却",
            "hint": "单位：秒（默认 5 秒），防止连续甩链接时刷屏。",
        },
    )
    interval_seconds: float = Field(
        1.5,
        ge=0,
        le=10,
        description="同一平台连续请求最小间隔",
        json_schema_extra={"label": "请求间隔", "hidden": True},
    )
    circuit_seconds: int = Field(
        600,
        ge=10,
        le=7200,
        description="连续失败三次后跳过故障源的时长",
        json_schema_extra={"label": "故障跳过时长", "hidden": True},
    )
    max_links: int = Field(
        2,
        ge=1,
        le=5,
        description="单条消息最多同时解析的链接数",
        json_schema_extra={"label": "单条最多解析", "hidden": True},
    )
    max_parallel: int = Field(
        4,
        ge=1,
        le=12,
        description="后台同时抓链接的并发数",
        json_schema_extra={"label": "抓取并发数", "hidden": True},
    )
    timeout_seconds: int = Field(
        18,
        ge=4,
        le=60,
        description="单次抓取总限时（秒）",
        json_schema_extra={"label": "网络超时秒数", "hidden": True},
    )
    cache_minutes: int = Field(
        60,
        ge=1,
        le=1440,
        description="解析后的正文、图卡和图片在本地缓存保留多久。",
        json_schema_extra={
            "label": "缓存保留时长",
            "hint": "单位：分钟（默认 60 分钟）。到期自动清理。",
        },
    )
    cache_megabytes: int = Field(
        500,
        ge=5,
        le=4000,
        description="本地缓存最多占用多少 MB 磁盘空间",
        json_schema_extra={"label": "缓存空间上限", "hidden": True},
    )


class ModelOptions(PluginConfigBase):
    """只影响麦麦聊天时自己读链接看到的内容，不改变发给群友的图卡样式。"""

    __ui_label__ = "麦麦阅读（给模型看）"
    __ui_icon__ = "sparkles"
    __ui_order__ = 40

    summarize: bool = Field(
        True,
        description="麦麦自己查超长文章时，先自动提炼要点再交给对话模型。",
        json_schema_extra={
            "label": "超长文自动总结",
            "hint": "仅用于麦麦聊天阅读，不影响群聊长图；关闭后会截断返回前段，麦麦仍可按页追读。",
        },
    )
    llm_summary_threshold: int = Field(
        2500,
        ge=200,
        le=12000,
        description="给麦麦读的正文超过多少字触发自动提炼。",
        json_schema_extra={
            "label": "模型阅读摘要阈值",
            "hint": "单位：字（默认 2500 字）。未超出时直接把完整文字交给麦麦。",
        },
    )
    page_chars: int = Field(
        2500,
        ge=200,
        le=12000,
        description="模型逐页精读长文时每页字数",
        json_schema_extra={"label": "精读每页字数", "hidden": True},
    )
    auto_image_grid: bool = Field(
        False,
        description="遇到几乎没字的纯图帖时，自动拼图让麦麦识图理解图片内容。",
        json_schema_extra={
            "label": "纯图帖自动识图",
            "hint": "默认关闭以省识图额度；关闭时麦麦仍可按需查看某一张图。",
        },
    )
    vision_model: str = Field(
        "",
        description="识图使用的模型任务名，留空自动沿用宿主默认配置。",
        json_schema_extra={
            "label": "识图模型任务",
            "placeholder": "一般留空即可；如需指定可填 model_config.toml 中的任务名",
            "hint": "留空会自动跟随麦麦本体的识图模型配置。",
        },
    )


class BotOptions(PluginConfigBase):
    """控制群里直接甩链接时，由机器人安静发出手机长图卡片给群友看（不写入麦麦对话记忆）。"""

    __ui_label__ = "群聊卡片（给人看）"
    __ui_icon__ = "image"
    __ui_order__ = 10

    enabled: bool = Field(
        False,
        description="群友分享已开启的平台链接、编号或分享卡时，回复手机长图卡片。",
        json_schema_extra={
            "label": "自动发解析卡片",
            "order": 1,
            "hint": "普通网页不发卡。平台分享可带附言，长度由下方设置控制。",
        },
    )
    max_share_context_chars: int = Field(
        100,
        ge=0,
        le=500,
        description="发链接时顺带附言不超过此字数也会自动出卡片；超过则视作正常聊天不打断（0 表示仅纯链接触发）。",
        json_schema_extra={
            "label": "附言字数上限",
            "order": 2,
            "hint": "单位：字（默认 100 字）。比如顺手写两句感想带个链接会出卡，大段长文讨论带链接不打断聊天。",
        },
    )
    card_theme: Literal["platform", "minimal", "dark"] = Field(
        "platform",
        description="群聊卡片使用的配色和界面风格。",
        json_schema_extra={
            "label": "卡片视觉风格",
            "order": 2,
            "enum_labels": {
                "platform": "跟随平台原风格（推荐：B站/GitHub/小红书各自还原）",
                "minimal": "简约浅色杂志风",
                "dark": "深色护眼模式",
            },
            "hint": "推荐选「跟随平台原风格」，不同平台会自动套用对应的专属排版和配色。",
        },
    )
    long_image: bool = Field(
        True,
        description="优先把整篇内容合成一张高清大长图发出，不在群里切成一堆碎片卡片。",
        json_schema_extra={
            "label": "默认单张大长图",
            "order": 3,
            "hint": "推荐保持开启：QQ 原生支持长图，手机点开一次滑到底，比切碎图更舒服。",
        },
    )
    layout: Literal["all_direct", "card_direct_attachments_forward", "all_forward"] = Field(
        "all_direct",
        description="群里发送大长图以及小红书/微博等图文原图的方式。",
        json_schema_extra={
            "label": "长图和原图发法",
            "order": 4,
            "enum_labels": {
                "all_direct": "长图直发，原图逐张发（推荐）",
                "card_direct_attachments_forward": "长图直发，原图折叠进合并转发",
                "all_forward": "全部打包进合并转发",
            },
            "hint": "小红书、酷安、微博、X 等图文帖会在长图后再发原图；公众号、知乎等文章类不重复单发插图。",
        },
    )
    max_send_images: int = Field(
        9,
        ge=0,
        le=20,
        description="小红书、酷安、微博、X 等图文帖在长图之外，最多发出几张原图。",
        json_schema_extra={
            "label": "图文最多发原图",
            "order": 5,
            "hint": "填 0 则只发大长图不单独发原图；公众号、知乎等文章配图已嵌在长图里，不会额外刷原图。",
        },
    )
    video: bool = Field(
        False,
        description="B 站或短视频链接发完封面长图后，是否额外下载并发送原视频（体积较大建议按需开启）。",
        json_schema_extra={
            "label": "发送原视频",
            "order": 6,
            "hint": "默认关闭：先发带封面时长和 AI 要点的信息卡片；开启后会额外发送符合下方体积与时长上限的视频。",
        },
    )
    video_megabytes: int = Field(
        30,
        ge=1,
        le=50,
        description="开启「发送原视频」后允许下载发送的最大文件体积（MB）。",
        json_schema_extra={
            "label": "视频体积上限",
            "order": 7,
            "depends_on": "video",
            "depends_value": True,
            "hint": "单位：MB（默认 30 MB），超过上限就不发视频文件。",
        },
    )
    video_seconds: int = Field(
        180,
        ge=1,
        le=600,
        description="开启「发送原视频」后允许发送的最大视频时长（秒）。",
        json_schema_extra={
            "label": "视频时长上限",
            "order": 8,
            "depends_on": "video",
            "depends_value": True,
            "hint": "单位：秒（默认 180 秒 = 3 分钟），超过时长就不发视频文件。",
        },
    )
    show_video_ai_summary: bool = Field(
        True,
        description="发 B 站视频卡片时，在封面下方展示官方 AI 总结与时间轴要点。",
        json_schema_extra={
            "label": "展示B站AI要点",
            "order": 9,
            "hint": "拿不到官方要点和字幕时，只展示封面、数据与简介。",
        },
    )
    translate: bool = Field(
        False,
        description="遇到外语推文或文章时，在群聊卡片底部附上简体中文翻译。",
        json_schema_extra={
            "label": "外文自动译成中文",
            "order": 10,
            "hint": "源站自带译文时直接复用，不额外消耗模型。",
        },
    )
    forward_full_text: bool = Field(
        True,
        description="超长文章主卡片先发精简要点后，是否同时把完整正文长图打包到合并转发里。",
        json_schema_extra={
            "label": "超长文附带全文",
            "order": 11,
            "hint": "仅当正文超过下方「长文改发概括阈值」时生效；GitHub 仓库简介页不触发此项。",
        },
    )
    card_summary_threshold: int = Field(
        1000,
        ge=150,
        le=10000,
        description="给群友发长图卡片时，正文超过多少字先提炼要点再放主卡。",
        json_schema_extra={
            "label": "卡片长文概括阈值",
            "order": 12,
            "hint": "单位：字（默认 1000 字）。调大可直接发更长的全文图卡，不压缩正文。",
        },
    )
    enabled_platforms: list[str] = Field(
        default_factory=list,
        description="旧版群聊卡片平台限制列表",
        json_schema_extra={
            "label": "仅这些平台发卡片",
            "hidden": True,
        },
    )
    floor_summary_threshold: int = Field(
        600,
        ge=100,
        le=10000,
        description="单楼层长文概括阈值",
        json_schema_extra={"label": "楼层概括阈值", "hidden": True},
    )
    max_pages: int = Field(
        12,
        ge=1,
        le=24,
        description="分页模式下最多切分几页卡片",
        json_schema_extra={"label": "最大分页数", "hidden": True},
    )

    @field_validator("enabled_platforms", mode="before")
    @classmethod
    def normalize_bot_platforms(cls, value):
        return _expand_platforms(value)


class Sources(PluginConfigBase):
    """选择开启哪些网站平台、多源故障切换顺序，以及可选登录环境变量。"""

    __ui_label__ = "平台与备用源"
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
        description="旧版启用平台列表（请使用「启用的平台」开关页）",
        json_schema_extra={
            "label": "启用的平台列表",
            "hidden": True,
        },
    )
    bilibili_sources: list[Literal["official", "vxbilibili", "external"]] = Field(
        default_factory=lambda: ["official", "vxbilibili", "external"],
        description="B 站链接的抓取接口尝试顺序，前面的失败自动换下一个。",
        json_schema_extra={
            "label": "B站抓取顺序",
            "enum_labels": {
                "official": "B站官方接口（支持 AI 总结与字幕，推荐）",
                "vxbilibili": "VxBilibili 备用镜像",
                "external": "自建解析服务",
            },
            "hint": "保持默认即可。",
        },
    )
    bilibili_sessdata_env: str = Field(
        "",
        description="可选：填入保存了 B 站 SESSDATA Cookie 的环境变量名字，用于读取登录态 AI 总结。",
        json_schema_extra={
            "label": "B站Cookie环境变量",
            "placeholder": "填环境变量名（如 BILIBILI_SESSDATA），别直接填 Cookie",
            "hint": "只发往 B 站官方接口；不填也能正常提取视频信息与封面。",
        },
    )
    github_sources: list[str] = Field(
        default_factory=lambda: ["https://api.github.com"],
        description="GitHub 接口地址列表，按顺序尝试（仅读取公开仓库）。",
        json_schema_extra={
            "label": "GitHub接口地址",
            "placeholder": "默认 https://api.github.com",
            "hint": "仅用于公开仓库、议题与版本发布信息。",
        },
    )
    github_token_env: str = Field(
        "",
        description="可选：填入保存 GitHub 令牌的环境变量名，用来提高公开接口调用次数上限。",
        json_schema_extra={
            "label": "GitHub令牌环境变量",
            "placeholder": "填环境变量名（如 GITHUB_TOKEN），别直接填密钥",
            "hint": "只发往 GitHub 官方接口。",
        },
    )
    twitter_sources: list[Literal["fxtwitter", "vxtwitter", "external"]] = Field(
        default_factory=lambda: ["fxtwitter", "vxtwitter", "external"],
        description="X（推特）推文的抓取接口尝试顺序。",
        json_schema_extra={
            "label": "X/推特抓取顺序",
            "enum_labels": {
                "fxtwitter": "FxTwitter 镜像（支持自带中文译文，推荐）",
                "vxtwitter": "VxTwitter 备用镜像",
                "external": "自建解析服务",
            },
        },
    )
    coolapk_sources: list[Literal["coolapk1s", "external", "official"]] = Field(
        default_factory=lambda: ["coolapk1s", "external", "official"],
        description="酷安动态的抓取尝试顺序。",
        json_schema_extra={
            "label": "酷安抓取顺序",
            "enum_labels": {
                "coolapk1s": "Coolapk1s 网页镜像（推荐）",
                "external": "自建解析服务",
                "official": "酷安官网页面",
            },
        },
    )
    zhihu_sources: list[Literal["official", "fxzhihu", "external"]] = Field(
        default_factory=lambda: ["official", "fxzhihu", "external"],
        description="知乎内容的抓取尝试顺序。",
        json_schema_extra={
            "label": "知乎抓取顺序",
            "enum_labels": {
                "official": "知乎官方公开页面",
                "fxzhihu": "FxZhihu 备用镜像",
                "external": "自建解析服务",
            },
        },
    )
    external_url: str = Field(
        "",
        description="可选：自己搭建的辅助解析接口地址，官方和公开镜像都失败时作为备用。",
        json_schema_extra={
            "label": "自建解析接口地址",
            "placeholder": "如 http://127.0.0.1:8787/extract；没有请留空",
            "hint": "一般留空即可，切勿填写不信任的第三方地址。",
        },
    )
    external_token_env: str = Field(
        "",
        description="自建解析接口使用的密钥环境变量名",
        json_schema_extra={"label": "自建解析密钥变量", "hidden": True},
    )
    max_comments: int = Field(
        5,
        ge=0,
        le=10,
        description="每条帖子或视频最多采集几条精选评论。",
        json_schema_extra={
            "label": "最多抓取评论条数",
            "hint": "填 0 则不抓评论（默认 5 条）。",
        },
    )
    max_media_items: int = Field(
        9,
        ge=0,
        le=15,
        description="解析帖子时最多保留多少张图片媒体。",
        json_schema_extra={
            "label": "最多抓取媒体个数",
            "hint": "默认 9 个，同时作为深读工具与原图抓取的数据源上限。",
        },
    )
    allow_cv: bool = Field(
        True,
        description="旧版 B 站专栏开关兼容字段",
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
                raise ValueError("接口地址须使用完整的 HTTP(S) 链接且不含账号密码与参数")
            if isinstance(value, list) and address.scheme != "https":
                raise ValueError("GitHub 备用接口须使用 HTTPS")
        return value


class NetworkOptions(PluginConfigBase):
    """控制是否使用系统代理；需要访问 GitHub 或 X 时保持默认跟随环境代理即可。"""

    __ui_label__ = "网络与代理"
    __ui_icon__ = "wifi"
    __ui_order__ = 85

    proxy_mode: Literal["env", "direct", "proxy_url"] = Field(
        default="env",
        description="选择自动跟随系统代理、直连不走代理，还是手动填代理地址。",
        json_schema_extra={
            "label": "代理模式",
            "order": 1,
            "enum_labels": {
                "env": "跟随系统或容器代理（推荐）",
                "direct": "直连不走代理",
                "proxy_url": "手动指定代理地址",
            },
            "hint": "容器或电脑已配置代理环境变量时，保持默认即可自动生效。",
        },
    )
    proxy_url: str = Field(
        default="",
        description="手动指定代理时使用的 HTTP(S) 代理地址。",
        json_schema_extra={
            "label": "代理地址",
            "order": 2,
            "depends_on": "proxy_mode",
            "depends_value": "proxy_url",
            "placeholder": "如 http://127.0.0.1:7890",
            "hint": "仅在选择「手动指定代理地址」时生效。",
        },
    )

    @model_validator(mode="after")
    def validate_proxy(self):
        if self.proxy_mode == "proxy_url":
            proxy = urlsplit(self.proxy_url)
            if proxy.scheme not in {"http", "https"} or not proxy.hostname:
                raise ValueError("代理地址须使用 HTTP 或 HTTPS")
        return self


class PlatformToggles(PluginConfigBase):
    """逐个开关需要识别与出卡的网站平台；关闭后对应链接不再解析或自动发图卡。"""

    __ui_label__ = "启用的平台"
    __ui_icon__ = "sliders"
    __ui_order__ = 15

    bilibili: bool = Field(
        True, description="哔哩哔哩（视频、专栏、动态）", json_schema_extra={"label": "哔哩哔哩", "order": 1}
    )
    github: bool = Field(
        True,
        description="GitHub（仓库、PR、Issue、Release）",
        json_schema_extra={"label": "GitHub平台", "order": 2},
    )
    xiaohongshu: bool = Field(
        True, description="小红书图文与笔记", json_schema_extra={"label": "小红书", "order": 3}
    )
    wechat: bool = Field(
        True, description="微信公众号文章与贴图", json_schema_extra={"label": "微信公众号", "order": 4}
    )
    x_twitter: bool = Field(
        True, description="X（Twitter）推文与图片", json_schema_extra={"label": "X / 推特", "order": 5}
    )
    weibo: bool = Field(
        True, description="微博正文、转发与头条文章", json_schema_extra={"label": "微博", "order": 6}
    )
    coolapk: bool = Field(
        True, description="酷安动态与评测长文", json_schema_extra={"label": "酷安", "order": 7}
    )
    xiaoheihe: bool = Field(
        True, description="小黑盒社区帖子", json_schema_extra={"label": "小黑盒", "order": 8}
    )
    douyin: bool = Field(
        True, description="抖音图文与短视频", json_schema_extra={"label": "抖音", "order": 9}
    )
    zhihu: bool = Field(
        True, description="知乎回答、专栏与想法", json_schema_extra={"label": "知乎", "order": 10}
    )
    nga: bool = Field(
        True, description="NGA 玩家社区帖子", json_schema_extra={"label": "NGA 玩家社区", "order": 11}
    )
    tieba: bool = Field(
        True, description="百度贴吧帖子", json_schema_extra={"label": "百度贴吧", "order": 12}
    )
    douban: bool = Field(
        True, description="豆瓣帖子与书影音条目", json_schema_extra={"label": "豆瓣", "order": 13}
    )


class PluginInfo(PluginConfigBase):
    config_version: str = Field(
        default="0.1.0",
        description="配置版本，由 Runner 管理",
        json_schema_extra={"label": "配置版本"},
    )


class Config(PluginConfigBase):
    plugin: PluginInfo = Field(default_factory=PluginInfo)
    enabled: bool = Field(
        True,
        description="总开关：开启后麦麦可按需读取平台链接，并支持群里自动发手机长图卡片。",
        json_schema_extra={
            "label": "启用麦麦深读",
            "order": 1,
            "hint": "开启后麦麦就能在聊天时查链接；若希望群友甩链接直接出长图，请同时打开下方「自动发解析卡片」。",
        },
    )
    show_advanced: bool = Field(
        False,
        description="展开平台备用源、麦麦阅读策略、防刷屏缓存与代理等高级选项。",
        json_schema_extra={
            "label": "显示高级设置",
            "order": 9,
            "hint": "平时默认即可；需要改抓取源、填环境变量、开见闻联动或配代理时再打开。",
        },
    )
    insights_enabled: bool = Field(
        False,
        description="开启后把群里解析到的公开分享同步给「麦麦见闻」用于日常整理。",
        json_schema_extra={
            "label": "联动麦麦见闻",
            "hint": "需同时在「麦麦见闻」里打开接收群分享开关；跨群分享会自动隐去来源群与分享人。",
        },
    )
    search_fallback: bool = Field(
        True,
        description="按需调用深读工具或接口时，允许 better-search 读取普通网页。",
        json_schema_extra={
            "label": "按需读取普通网页",
            "hint": "不触发群聊自动读取或发卡，不覆盖已关闭的平台或内容类型。",
        },
    )
    insights_web_enabled: bool = Field(
        False,
        description="允许为见闻在后台读取群里分享的普通网页，不发卡，不接管聊天。",
        json_schema_extra={
            "label": "见闻采集普通网页",
            "hint": "默认关闭。需开启见闻联动，并同时通过见闻采集规则和 better-search 的会话范围检查。",
        },
    )
    bot: BotOptions = Field(default_factory=BotOptions)
    platforms: PlatformToggles = Field(default_factory=PlatformToggles)
    sources: Sources = Field(default_factory=Sources)
    kinds: ContentKinds = Field(default_factory=ContentKinds)
    model: ModelOptions = Field(default_factory=ModelOptions)
    limits: Limits = Field(default_factory=Limits)
    network: NetworkOptions = Field(default_factory=NetworkOptions)
    scope: ScopeConfig = Field(default_factory=ScopeConfig, description="独立控制哪些群或私聊启用深读")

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

    @model_validator(mode="after")
    def sync_platform_toggles(self):
        all_names = list(PlatformToggles.model_fields)
        if "enabled_platforms" in self.sources.model_fields_set and not self.platforms.model_fields_set:
            active = set(self.sources.enabled_platforms)
            for name in all_names:
                setattr(self.platforms, name, name in active)
        else:
            self.sources.enabled_platforms = [name for name in all_names if getattr(self.platforms, name)]
        return self


_BASIC_FIELDS = ["enabled", "show_advanced", "bot", "platforms"]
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
