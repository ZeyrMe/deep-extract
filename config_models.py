from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit

from maibot_sdk import Field, PluginConfigBase
from pydantic import field_validator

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
    bilibili_video: bool = Field(True, description="哔哩哔哩视频链接")
    bilibili_bare_bv: bool = Field(True, description="消息中的裸 BV 号")
    bilibili_bare_av: bool = Field(True, description="消息中的裸 AV 号")
    bilibili_cv: bool = Field(True, description="哔哩哔哩专栏 CV 链接与裸号")
    bilibili_dynamic: bool = Field(True, description="哔哩哔哩动态与 opus 链接")
    bilibili_bangumi: bool = Field(True, description="哔哩哔哩番剧链接")
    bilibili_ai_summary: bool = Field(True, description="优先获取 B 站官方 AI 视频总结")
    bilibili_subtitle: bool = Field(True, description="官方 AI 总结不可用时降级获取自动或 CC 字幕")
    github_repo: bool = Field(True, description="GitHub 仓库主页与 README")
    github_issue_pr: bool = Field(True, description="GitHub Issue 与 PR")
    github_release: bool = Field(True, description="GitHub Release 详情")
    github_list: bool = Field(True, description="GitHub Issues/PRs/Releases 列表页")
    github_floor: bool = Field(True, description="GitHub Issue/PR 单条评论锚点")
    comments: bool = Field(True, description="提取公开精选评论")
    quote_repost: bool = Field(True, description="提取微博与 X 的嵌套转发或引用原帖")
    floor_anchor: bool = Field(True, description="提取论坛或知乎特定楼层与评论锚点")


class Limits(PluginConfigBase):
    dedupe_seconds: int = Field(180, ge=0, le=3600, description="同会话的内容去重窗口（秒）")
    cooldown_seconds: float = Field(5, ge=0, le=60, description="自动解析的会话冷却（秒）")
    interval_seconds: float = Field(1.5, ge=0, le=10, description="同平台请求最小间隔（秒）")
    circuit_seconds: int = Field(600, ge=10, le=7200, description="故障源暂停尝试的时间（秒）")
    max_links: int = Field(2, ge=1, le=5, description="每条消息最多自动解析的链接数")
    max_parallel: int = Field(4, ge=1, le=12, description="同时提取的文档数量上限")
    timeout_seconds: int = Field(18, ge=4, le=60, description="包含限速排队的单次网络预算（秒）")
    cache_minutes: int = Field(60, ge=1, le=1440, description="缓存有效时间（分钟）")
    cache_megabytes: int = Field(500, ge=5, le=4000, description="磁盘缓存容量上限（MB）")


class ModelOptions(PluginConfigBase):
    summarize: bool = True
    llm_summary_threshold: int = Field(2500, ge=200, le=12000)
    page_chars: int = Field(2500, ge=200, le=12000)
    auto_image_grid: bool = False
    vision_model: str = Field("", description="启用识图时使用的模型名。留空使用宿主图片任务配置")


class BotOptions(PluginConfigBase):
    enabled: bool = Field(False, description="在范围内的 QQ 群自动输出静默卡片")
    enabled_platforms: list[str] = Field(
        default_factory=list, description="限定触发 BOT 静默卡片的平台；留空则跟随已启用平台"
    )
    card_theme: Literal["platform", "minimal", "dark"] = Field(
        "platform", description="卡片视觉主题：platform（按平台风格）、minimal（极简白）、dark（暗色）"
    )
    show_video_ai_summary: bool = Field(True, description="在 B 站视频卡片中展示官方 AI 总结或字幕要点")
    card_summary_threshold: int = Field(1000, ge=150, le=10000)
    floor_summary_threshold: int = Field(600, ge=100, le=10000)
    forward_full_text: bool = True
    translate: bool = False
    max_pages: int = Field(12, ge=1, le=24)
    layout: Literal["card_direct_attachments_forward", "all_direct", "all_forward"] = (
        "card_direct_attachments_forward"
    )
    video: bool = False
    video_megabytes: int = Field(30, ge=1, le=50)
    video_seconds: int = Field(180, ge=1, le=600)

    @field_validator("enabled_platforms", mode="before")
    @classmethod
    def normalize_bot_platforms(cls, value):
        return _expand_platforms(value)


class Sources(PluginConfigBase):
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
        ]
    )
    kinds: ContentKinds = Field(default_factory=ContentKinds)
    bilibili_sources: list[Literal["official", "vxbilibili", "external"]] = Field(
        default_factory=lambda: ["official", "vxbilibili", "external"]
    )
    bilibili_sessdata_env: str = Field(
        "",
        description="可选 B 站登录态 SESSDATA 的环境变量名，仅发往官方 api.bilibili.com 用于获取视频 AI 总结与字幕",
    )
    github_sources: list[str] = Field(default_factory=lambda: ["https://api.github.com"])
    coolapk_sources: list[Literal["coolapk1s", "external", "official"]] = Field(
        default_factory=lambda: ["coolapk1s", "external", "official"]
    )
    twitter_sources: list[Literal["fxtwitter", "vxtwitter", "external"]] = Field(
        default_factory=lambda: ["fxtwitter", "vxtwitter", "external"]
    )
    zhihu_sources: list[Literal["official", "fxzhihu", "external"]] = Field(
        default_factory=lambda: ["official", "fxzhihu", "external"]
    )
    github_token_env: str = Field(
        "", description="可选 GitHub 公共内容配额令牌的环境变量名。私有仓库始终排除"
    )
    external_url: str = Field("", description="可选的受信解析侧车端点，仅由管理员配置")
    external_token_env: str = ""
    allow_cv: bool = True
    max_comments: int = Field(5, ge=0, le=10)
    max_media_items: int = Field(9, ge=0, le=15)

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
                raise ValueError("端点需是无凭据、查询或锚点的 HTTP(S) 地址")
            if isinstance(value, list) and address.scheme != "https":
                raise ValueError("GitHub 备用源需使用 HTTPS")
        return value


class Config(PluginConfigBase):
    enabled: bool = True
    insights_enabled: bool = Field(False, description="授权向麦麦见闻转交群分享及其分享者署名")
    scope: ScopeConfig = Field(default_factory=ScopeConfig)
    limits: Limits = Field(default_factory=Limits)
    model: ModelOptions = Field(default_factory=ModelOptions)
    bot: BotOptions = Field(default_factory=BotOptions)
    sources: Sources = Field(default_factory=Sources)
