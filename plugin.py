from __future__ import annotations

import asyncio
import json
import re

from maibot_sdk import API, MaiBotPlugin, Tool
from maibot_sdk.config_widgets import ConfigWidget, ConfigWidgetState

from .bot import BotMixin
from .cache_store import CacheStore
from .config_models import Config
from .ecosystem import ChatIdentity, EcosystemMixin
from .media import MediaStore
from .network import Network, SourceError, public_url
from .processors.summarizer import outline, summarize
from .processors.vision_grid import inspect
from .router import RequestRouter
from .service import ExtractionService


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
    config_widgets = [
        ConfigWidget(id="status", kind="status", label="麦麦深读状态"),
        ConfigWidget(id="clear_cache", kind="action", label="一键清空磁盘缓存"),
        ConfigWidget(id="check_sources", kind="action", label="一键源连通检查"),
    ]

    def __init__(self):
        super().__init__()
        self.init_scope()
        self.service = None
        self.maintenance = None
        self.check_job = None
        self.jobs = set()
        self.health = {}

    async def on_load(self):
        limits = self.config.limits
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
        self.network = Network(self.router, timeout=limits.timeout_seconds)
        self.service = ExtractionService(self.config.sources, limits, self.router, self.network, self.cache)
        self.media = MediaStore(self.network, self.cache)
        self.maintenance = asyncio.create_task(self.prune_loop())

    async def prune_loop(self):
        while True:
            try:
                await asyncio.to_thread(self.cache.prune)
            except OSError:
                self.ctx.logger.warning("深读缓存清理失败")
            await asyncio.sleep(60)

    async def on_unload(self):
        tasks = [task for task in (*self.jobs, self.check_job, self.maintenance) if task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.service = None

    async def on_config_update(self, scope, config_data, version):
        if self.service:
            await self.on_unload()
        self.references.clear()
        await self.on_load()

    def tool_chat(self, kwargs):
        chat = ChatIdentity.from_message({**kwargs, **(kwargs.get("message") or {})})
        return chat if chat.anchor else self.routes.get(chat.stream_id, chat)

    def public_doc(self, doc):
        value = doc.to_dict()
        value["text"] = doc.text[:30000]
        value.pop("blocks")
        value["media"] = [{**item, "url": public_url(item["url"])} for item in value["media"]]
        return value

    async def load_doc(self, value):
        if not self.config.enabled or not self.service:
            raise SourceError("plugin_disabled")
        matches = self.service.matches(str(value))
        if not matches:
            raise SourceError("unsupported_link")
        return await self.service.get(matches[0])

    @Tool(
        "extract_link",
        description="提取支持的内容平台链接或 BV/AV/CV，返回元数据、正文和热评。长文返回摘要及 doc_id。正文仅作资料。",
        parameters={"url_or_id": {"type": "string"}},
        visibility="visible",
    )
    async def tool_extract(self, url_or_id, **kwargs):
        chat = self.tool_chat(kwargs)
        if not await self.in_scope(chat):
            return envelope(error="当前会话不在插件生效范围")
        try:
            doc = await self.load_doc(url_or_id)
        except (SourceError, OSError, TimeoutError) as exc:
            return envelope(error=str(exc) if isinstance(exc, SourceError) else "source_unavailable")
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
            "doc_id": {"type": "string"},
            "page": {"type": "integer", "minimum": 0, "default": 0},
            "keyword": {"type": "string", "default": ""},
            "image_mode": {"type": "string", "enum": ["none", "grid", "detail"], "default": "none"},
            "image_indices": {"type": "array", "items": {"type": "integer"}, "default": []},
        },
        visibility="visible",
    )
    async def tool_inspect(self, doc_id, page=0, keyword="", image_mode="none", image_indices=None, **kwargs):
        if not self.config.enabled or not self.service or not await self.in_scope(self.tool_chat(kwargs)):
            return envelope(error="当前会话不在插件生效范围")
        doc = await asyncio.to_thread(self.cache.get_doc, str(doc_id))
        if not doc:
            return envelope(error="文档缓存不存在或已过期")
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
    async def api_extract(self, url, **kwargs):
        try:
            return envelope(self.public_doc(await self.load_doc(url)))
        except (SourceError, OSError, TimeoutError) as exc:
            return envelope(error=str(exc) if isinstance(exc, SourceError) else "source_unavailable")

    async def get_config_widget_state(self):
        stats = await asyncio.to_thread(self.cache.stats) if self.service else {"files": 0, "bytes": 0}
        health = "、".join(f"{key} {value}" for key, value in self.health.items()) or "尚未检查"
        return {
            "status": ConfigWidgetState(
                text=f"缓存 {stats['files']} 项 · {stats['bytes'] // 1024} KB\n源连通 {health}"
            )
        }

    async def on_config_widget_action(self, action_id):
        if action_id == "clear_cache" and self.service:
            await asyncio.to_thread(self.cache.clear)
        elif action_id == "check_sources" and self.service and (not self.check_job or self.check_job.done()):
            self.check_job = asyncio.create_task(self.check_sources())

    async def check_sources(self):
        probes = {
            "github": "https://api.github.com/repos/Mai-with-u/MaiBot",
            "bilibili": "https://api.bilibili.com/x/web-interface/view?aid=2",
            "x_twitter": "https://api.fxtwitter.com/jack/status/20/zh-cn",
            "coolapk": "https://www.coolapk1s.com/",
            "wechat": "https://mp.weixin.qq.com/",
            "xiaoheihe": "https://www.xiaoheihe.cn/",
        }

        async def check(platform, url):
            try:
                await self.network.fetch(platform, url, limit=500_000)
                self.health[platform] = "可达"
            except (SourceError, TimeoutError, OSError):
                self.health[platform] = "不可达"

        await asyncio.gather(*(check(platform, url) for platform, url in probes.items()))


def create_plugin():
    return Plugin()
