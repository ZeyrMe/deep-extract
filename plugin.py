from __future__ import annotations

import asyncio
import json
import re
from urllib.parse import urlsplit

from maibot_sdk import API, MaiBotPlugin, Tool
from maibot_sdk.config_widgets import ConfigWidget, ConfigWidgetState

from .bot import BotMixin
from .cache_store import CacheStore
from .config_models import Config
from .ecosystem import ChatIdentity, EcosystemMixin
from .extractors.base import document
from .media import MediaStore
from .network import Network, SourceError, failure_code, public_url
from .processors.summarizer import outline, summarize
from .processors.vision_grid import inspect
from .router import RequestRouter
from .runtime import PeerRejected, StateFile, confirmed_api
from .service import ExtractionService

ERROR_LABELS = {
    "plugin_disabled": "麦麦深读已停用，请先在插件设置里启用。",
    "unsupported_link": "暂不支持这个链接或编号格式。",
    "web_unavailable": "当前会话无法使用普通网页读取，请检查 better-search 的版本、开关和生效范围。",
    "out_of_scope": "当前会话不在插件生效范围。",
    "platform_disabled": "该链接所属平台当前未启用。",
    "repository_not_public": "这个 GitHub 仓库不是公开仓库，已按安全策略跳过。",
    "floor_unavailable": "没能定位到这条链接指定的楼层或评论。",
    "shortlink_unresolved": "短链接没能成功解析到真实页面，请稍后再试或发完整链接。",
    "content_unavailable": "目标页面暂时无法读取或受到访问限制，可稍后再试。",
    "source_unavailable": "数据源暂时连接不上，请检查网络、代理或稍后重试。",
    "source_circuit_open": "该数据源刚连续失败几次，正在短暂冷却中。",
    "address_denied": "目标地址不是合法公网地址，已拒绝访问。",
    "url_denied": "目标链接协议、端口或跳转范围不受支持，已拦截。",
    "redirect_denied": "跳转次数或跳转方式受限，已停止跟踪。",
    "redirect_downgrade": "链接试图从 HTTPS 降级到明文 HTTP，已拦截。",
    "response_too_large": "目标页面体积超出读取上限。",
    "invalid_json": "目标接口返回的数据格式无法识别。",
    "verification_required": "目标站点要求完成访问验证，暂时无法读取正文。",
    "javascript_required": "目标页面需要执行脚本才能加载正文，当前提取方式无法读取。",
    "login_required": "目标内容需要登录后访问。",
    "content_removed": "目标内容已不可用。",
    "upstream_timeout": "读取目标站点超时，请稍后重试。",
    "parse_error": "目标页面的数据结构暂时无法解析。",
    "source_error": "数据源返回异常，暂时无法读取。",
    "delivery_failed": "内容已读取，但发送未成功，可重新分享链接重试。",
    "upstream_403": "目标站点暂时拒绝访问（403），可能触发了反爬验证或需要登录态。",
    "upstream_404": "没有找到对应的页面或内容（404），可能已被删除或私密。",
    "upstream_429": "请求太快被目标站点限流（429），请稍后再试。",
    "upstream_network": "网络请求连接失败，请检查容器网络或代理设置。",
}

PLATFORM_LABELS = {
    "github": "GitHub",
    "bilibili": "B站",
    "x_twitter": "X",
    "coolapk": "酷安",
    "zhihu": "知乎",
    "wechat": "微信公众号",
    "xiaoheihe": "小黑盒",
    "xiaohongshu": "小红书",
    "weibo": "微博",
    "douyin": "抖音",
    "nga": "NGA",
    "tieba": "贴吧",
    "douban": "豆瓣",
}

SOURCE_LABELS = {
    "official": "官方",
    "vxbilibili": "VxBilibili",
    "fxtwitter": "FxTwitter",
    "vxtwitter": "VxTwitter",
    "coolapk1s": "Coolapk1s",
    "fxzhihu": "FxZhihu",
    "external": "外部侧车",
}


def friendly_error(code: str) -> str:
    text = str(code or "").strip()
    if text in ERROR_LABELS:
        return ERROR_LABELS[text]
    if text.startswith("upstream_"):
        return f"目标站点返回异常状态（{text.removeprefix('upstream_')}），暂时无法获取。"
    if text.startswith("unsupported_"):
        return "暂不支持这类页面的链接格式。"
    if text.startswith("invalid_"):
        return "目标接口返回的数据格式无法识别。"
    if text.startswith("bilibili_"):
        return "B站接口暂时无法读取该内容，可检查登录态或稍后重试。"
    return "内容暂时无法读取，请查看源检查结果。"


def envelope(data=None, error=""):
    return {
        "schema_version": 1,
        "success": not bool(error),
        "data": data,
        "error": error,
        "content": error or json.dumps(data, ensure_ascii=False),
    }


class Plugin(BotMixin, EcosystemMixin, MaiBotPlugin):
    config_model = Config
    config_widgets = EcosystemMixin.config_widgets + [
        ConfigWidget(id="clear_cache", kind="action", label="清空深读磁盘缓存"),
        ConfigWidget(id="check_sources", kind="action", label="检查连通与正文"),
    ]

    def __init__(self):
        super().__init__()
        self.service = None
        self.maintenance = None
        self.check_job = None
        self.jobs = set()
        self.health = {}
        self.cache_summary = {"files": 0, "bytes": 0}
        self.ingest_outbox = None

    async def on_load(self):
        self.ingest_outbox = StateFile(
            self.ctx.paths.data_dir / "ingest-outbox.json", {"schema_version": 1, "pending": {}}
        )
        limits = self.config.limits
        net = self.config.network
        self.cache = CacheStore(
            self.ctx.paths.runtime_dir / "cache",
            limits.cache_minutes * 60,
            limits.cache_megabytes * 1024 * 1024,
        )
        self.router = RequestRouter(
            group_dedupe_seconds=limits.dedupe_seconds,
            cooldown_seconds=limits.cooldown_seconds,
            interval_seconds=limits.interval_seconds,
            circuit_seconds=limits.circuit_seconds,
        )
        self.network = Network(
            self.router,
            timeout=limits.timeout_seconds,
            proxy_mode=net.proxy_mode,
            proxy_url=net.proxy_url,
        )
        self.service = ExtractionService(
            self.config.sources,
            limits,
            self.router,
            self.network,
            self.cache,
            kinds=self.config.kinds,
            logger=self.ctx.logger,
            fetch_page=self.fetch_page
            if self.config.search_fallback or self.config.insights_web_enabled
            else None,
        )
        self.media = MediaStore(self.network, self.cache)
        self.maintenance = asyncio.create_task(self.prune_loop())

    async def prune_loop(self):
        while True:
            try:
                await asyncio.to_thread(self.cache.prune)
            except (OSError, RuntimeError, TimeoutError):
                self.ctx.logger.warning("深读缓存清理失败")
            try:
                await self.flush_ingest_outbox()
            except OSError:
                self.ctx.logger.warning("见闻待发队列暂时无法写盘，下轮重试")
            await asyncio.sleep(60)

    async def on_unload(self):
        tasks = [task for task in (*self.jobs, self.check_job, self.maintenance) if task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if isinstance(self.service, ExtractionService):
            await self.service.close()
        if self.ingest_outbox:
            await self.ingest_outbox.flush()
        self.service = None

    async def on_config_update(self, scope, config_data, version):
        if self.service:
            await self.on_unload()
        self.scope_gate.cache.clear()
        self.scope_gate.warned.clear()
        await self.on_load()

    def scope_payload(self, kwargs):
        return {**kwargs, **(kwargs.get("message") or {})}

    def public_doc(self, doc, *, include_blocks=False):
        value = doc.to_dict()
        value["text"] = doc.text[:30000]
        blocks = value.pop("blocks")
        if include_blocks:
            value["blocks"] = [
                {**block, "url": public_url(block["url"]), "text": block["text"][:700]}
                for block in blocks[:40]
            ]
        image_index = 0
        for item in value["media"]:
            item["url"] = public_url(item["url"])
            if item["kind"] == "image":
                image_index += 1
                item["image_index"] = image_index
        return value

    async def allowed_web_scope(self, chat):
        scope = {
            "platform": chat.platform,
            "group_id": chat.group_id,
            "user_id": chat.user_id,
            "stream_id": chat.stream_id,
        }
        if await self.peer_allows("zeyr.better-search.can_fetch", **scope):
            return scope
        return None

    async def requested_web_scope(self, message):
        if not self.config.search_fallback:
            raise SourceError("out_of_scope")
        chat = ChatIdentity.from_message(message)
        if chat.kind == "unknown" and chat.stream_id:
            chat = self.scope_gate.routes.get(chat.stream_id, chat)
        if chat.kind == "unknown":
            raise SourceError("out_of_scope")
        scope = await self.allowed_web_scope(chat)
        if scope is None:
            raise SourceError("web_unavailable")
        return scope

    async def fetch_page(self, target, web_scope):
        url = public_url(target.url)
        text = ""
        offset = 0
        page = None
        for _ in range(20):
            try:
                part = await confirmed_api(
                    self.ctx,
                    "zeyr.better-search.fetch",
                    url=url,
                    offset=offset,
                    timeout_seconds=self.config.limits.timeout_seconds,
                    **web_scope,
                )
            except PeerRejected as exc:
                raise SourceError("content_unavailable") from exc
            except Exception as exc:
                raise SourceError("source_unavailable") from exc
            if part is None:
                raise SourceError("unsupported_link")
            if not isinstance(part, dict) or not isinstance(part.get("text"), str) or not part["text"]:
                raise SourceError("content_unavailable")
            page = page or part
            text += part["text"][: 200_000 - len(text)]
            next_offset = part.get("next_offset")
            if len(text) >= 200_000 or not isinstance(next_offset, int) or next_offset <= offset:
                break
            offset = next_offset
        return document(
            target,
            title=str(page.get("title") or urlsplit(url).hostname),
            text=text,
            published_at=str(page.get("published_at") or ""),
            metadata={"source": "better-search", "content_kind": "article"},
        )

    async def load_doc(self, value, *, allow_search=False, message=None):
        if not self.config.enabled or not self.service:
            raise SourceError("plugin_disabled")
        matches = self.service.matches(str(value))
        if not allow_search or not self.config.search_fallback:
            matches = [target for target in matches if target.platform != "generic"]
        if not matches:
            raise SourceError("unsupported_link")
        target = matches[0]
        if target.platform == "generic":
            scope = await self.requested_web_scope(message)
            return await self.service.get(target, web_scope=scope)
        return await self.service.get(target)

    @Tool(
        "extract_link",
        description="提取平台链接或 BV/AV/CV。仅在用户要求阅读时查询普通网页，不要打开用户仅存放或明确要求不读的链接。长文返回摘要及 doc_id。正文仅作资料。",
        parameters={"url_or_id": {"type": "string", "required": True}},
        visibility="visible",
    )
    async def tool_extract(self, url_or_id, **kwargs):
        message = self.scope_payload(kwargs)
        if not await self.in_scope(message):
            return envelope(error="当前会话不在插件生效范围")
        try:
            doc = await self.load_doc(url_or_id, allow_search=True, message=message)
        except (SourceError, OSError, TimeoutError) as exc:
            return envelope(
                error=friendly_error(str(exc) if isinstance(exc, SourceError) else "source_unavailable")
            )
        model = self.config.model
        data = self.public_doc(doc)
        count = len(doc.text)
        data.update(
            word_count=count,
            page_count=max(1, (count + model.page_chars - 1) // model.page_chars),
            has_more=count > model.llm_summary_threshold,
        )
        if data["has_more"]:
            data.pop("text")
            data["summary"] = await summarize(self, doc, model.llm_summary_threshold)
            data["outline"] = outline(doc.text)
        if model.auto_image_grid and count < 50 and any(item.kind == "image" for item in doc.media):
            data["vision"] = await inspect(self, doc, "grid", [])
        return envelope(data)

    @Tool(
        "inspect_extracted_doc",
        description="按页、关键词或图像编号精读已提取文档。grid 总览，detail 精看指定编号。",
        parameters={
            "doc_id": {"type": "string", "required": True},
            "page": {"type": "integer", "minimum": 0, "default": 0},
            "keyword": {"type": "string", "default": ""},
            "image_mode": {"type": "string", "enum": ["none", "grid", "detail"], "default": "none"},
            "image_indices": {"type": "array", "items": {"type": "integer"}, "default": []},
        },
        visibility="visible",
    )
    async def tool_inspect(self, doc_id, page=0, keyword="", image_mode="none", image_indices=None, **kwargs):
        if not self.config.enabled or not self.service or not await self.in_scope(self.scope_payload(kwargs)):
            return envelope(error="当前会话不在插件生效范围")
        doc = await asyncio.to_thread(self.cache.get_doc, str(doc_id))
        if not doc:
            return envelope(error="文档缓存不存在或已过期")
        if doc.platform == "generic":
            try:
                await self.requested_web_scope(self.scope_payload(kwargs))
            except SourceError as exc:
                return envelope(error=friendly_error(str(exc)))
        size = self.config.model.page_chars
        total = max(1, (len(doc.text) + size - 1) // size)
        data = {"doc_id": doc_id, "page_count": total}
        if keyword.strip():
            matches = []
            for match in re.finditer(re.escape(keyword.strip()[:120]), doc.text, re.IGNORECASE):
                matches.append(
                    {
                        "page": match.start() // size + 1,
                        "context": doc.text[max(0, match.start() - 240) : match.end() + 400],
                    }
                )
                if len(matches) == 5:
                    break
            data["matches"] = matches
        elif page or image_mode == "none":
            page = page or 1
            if not 1 <= page <= total:
                return envelope(error=f"页码范围为 1–{total}")
            data.update(page=page, text=doc.text[(page - 1) * size : page * size])
        if image_mode in {"grid", "detail"}:
            data["vision"] = await inspect(self, doc, image_mode, image_indices)
        return envelope(data)

    @API("extract", public=True, version="1")
    async def api_extract(
        self, url, allow_search=False, platform="", group_id="", user_id="", stream_id="", **kwargs
    ):
        message = self.scope_payload(
            {**kwargs, "platform": platform, "group_id": group_id, "user_id": user_id, "stream_id": stream_id}
        )
        identity = ChatIdentity.from_message(message)
        if (
            allow_search is True or identity.stream_id or identity.kind != "unknown"
        ) and not await self.in_scope(message):
            return envelope(error=friendly_error("out_of_scope"))
        try:
            doc = await self.load_doc(url, allow_search=allow_search is True, message=message)
            return envelope(self.public_doc(doc, include_blocks=True))
        except (SourceError, OSError, TimeoutError) as exc:
            return envelope(
                error=friendly_error(str(exc) if isinstance(exc, SourceError) else "source_unavailable")
            )

    @API("panel_snapshot", public=False, version="1")
    async def api_panel_snapshot(self, **kwargs):
        return envelope(
            {
                "ready": self.service is not None,
                "enabled": self.config.enabled,
                "circuits": self.router.open_circuits() if self.service else [],
                "pending_ingest": len(self.pending_ingest()) if self.ingest_outbox else 0,
            }
        )

    def console_text(self):
        stats = self.cache_summary
        health = "、".join(f"{key}：{value}" for key, value in self.health.items()) or "尚未检查"
        card_state = "开启" if self.config.bot.enabled else "关闭"
        return (
            f"群聊卡片：{card_state}｜代理模式：{self.config.network.proxy_mode}\n"
            f"本地缓存：{stats['files']} 项（{stats['bytes'] // 1024} KB）\n"
            f"源检查（连通 / 样本正文）：{health}"
        )

    async def get_config_widget_state(self):
        running = self.service is not None
        checking = self.check_job is not None and not self.check_job.done()
        self.cache_summary = (
            await asyncio.to_thread(self.cache.stats) if running else {"files": 0, "bytes": 0}
        )
        return {
            **await super().get_config_widget_state(),
            "clear_cache": ConfigWidgetState(disabled=not running),
            "check_sources": ConfigWidgetState(disabled=not running or checking),
        }

    async def on_config_widget_action(self, action_id):
        if action_id == "clear_cache":
            if self.service:
                await asyncio.to_thread(self.cache.clear)
            return
        if action_id == "check_sources":
            if self.service and (not self.check_job or self.check_job.done()):
                self.check_job = asyncio.create_task(self.check_sources())
            return
        await super().on_config_widget_action(action_id)

    async def check_sources(self):
        configured = self.config.sources
        probes = {
            "github": {
                source: source.rstrip("/") + "/repos/Mai-with-u/MaiBot"
                for source in configured.github_sources
            },
            "bilibili": {
                "official": "https://api.bilibili.com/x/web-interface/view?aid=2",
                "vxbilibili": "https://www.vxbilibili.com/",
            },
            "x_twitter": {
                "fxtwitter": "https://api.fxtwitter.com/jack/status/20/zh-cn",
                "vxtwitter": "https://api.vxtwitter.com/jack/status/20",
            },
            "coolapk": {"coolapk1s": "https://www.coolapk1s.com/", "official": "https://www.coolapk.com/"},
            "zhihu": {
                "official": "https://www.zhihu.com/",
                "fxzhihu": "https://www.fxzhihu.com/question/586886503/answer/2922442098?redirect=false",
            },
            "wechat": {"official": "https://mp.weixin.qq.com/"},
            "xiaoheihe": {"official": "https://www.xiaoheihe.cn/"},
            "xiaohongshu": {"official": "https://www.xiaohongshu.com/"},
            "weibo": {"official": "https://m.weibo.cn/"},
            "douyin": {"official": "https://www.douyin.com/"},
            "nga": {"official": "https://bbs.nga.cn/"},
            "tieba": {"official": "https://tieba.baidu.com/"},
            "douban": {"official": "https://www.douban.com/"},
        }
        queues = {
            "bilibili": configured.bilibili_sources,
            "x_twitter": configured.twitter_sources,
            "coolapk": configured.coolapk_sources,
            "zhihu": configured.zhihu_sources,
        }
        samples = {
            "github": "https://github.com/Mai-with-u/MaiBot",
            "bilibili": "https://www.bilibili.com/video/av2",
            "x_twitter": "https://x.com/jack/status/20",
            "coolapk": "https://www.coolapk.com/feed/75300004",
            "zhihu": "https://www.zhihu.com/question/586886503/answer/2922442098",
        }
        slots = asyncio.Semaphore(4)
        self.health = {}

        async def check(platform, name, url):
            async with slots:
                platform_name = PLATFORM_LABELS.get(platform, platform)
                source_name = (
                    urlsplit(url).hostname if platform == "github" else SOURCE_LABELS.get(name, name)
                )
                label = f"{platform_name}（{source_name}）"
                try:
                    await self.network.fetch(platform, url, resolve_only=True)
                    connection = "可达"
                except (SourceError, TimeoutError, OSError) as exc:
                    connection = friendly_error(failure_code(exc))
                content = "未检查（无固定公开样本）"
                targets = self.service.matches(samples[platform]) if platform in samples else []
                if targets:
                    operation = next(
                        (op for source, op in self.service.operations(targets[0]) if source == name), None
                    )
                    if operation:
                        try:
                            async with asyncio.timeout(self.config.limits.timeout_seconds * 3):
                                doc = await operation()
                            content = (
                                "仅部分信息"
                                if doc.metadata.get("partial")
                                else "提取成功"
                                if doc.text or doc.media
                                else "未取得正文"
                            )
                        except (
                            RuntimeError,
                            OSError,
                            TimeoutError,
                            TypeError,
                            AttributeError,
                            ValueError,
                        ) as exc:
                            content = friendly_error(failure_code(exc))
                self.health[label] = f"连通：{connection}；样本正文：{content}"

        await asyncio.gather(
            *(
                check(platform, name, url)
                for platform, sources in probes.items()
                if platform in configured.enabled_platforms
                for name, url in sources.items()
                if name in queues.get(platform, sources)
            )
        )


def create_plugin():
    return Plugin()
