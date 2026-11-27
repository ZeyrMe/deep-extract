from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit

from maibot_sdk import Field, PluginConfigBase
from pydantic import field_validator

from .ecosystem import ScopeConfig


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
            "forum",
        ]
    )
    bilibili_sources: list[Literal["official", "vxbilibili", "external"]] = Field(
        default_factory=lambda: ["official", "vxbilibili"]
    )
    github_sources: list[str] = Field(default_factory=lambda: ["https://api.github.com"])
    coolapk_sources: list[Literal["coolapk1s", "external", "official"]] = Field(
        default_factory=lambda: ["coolapk1s", "external", "official"]
    )
    twitter_sources: list[Literal["fxtwitter", "vxtwitter", "external"]] = Field(
        default_factory=lambda: ["fxtwitter", "vxtwitter"]
    )
    zhihu_sources: list[Literal["official", "fxzhihu", "external"]] = Field(
        default_factory=lambda: ["official", "fxzhihu", "external"]
    )
    github_token_env: str = Field(
        "", description="可选 GitHub 公共内容配额令牌的环境变量名。私有仓库始终排除"
    )
    cookie_envs: dict[str, str] = Field(
        default_factory=dict, description="平台到 Cookie 环境变量名的映射。Cookie 提取结果限定当前会话"
    )
    external_url: str = Field("", description="可选的受信解析侧车端点，仅由管理员配置")
    external_token_env: str = ""
    allow_cv: bool = True
    max_comments: int = Field(5, ge=0, le=10)
    max_media_items: int = Field(9, ge=0, le=15)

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
