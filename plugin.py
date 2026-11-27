from __future__ import annotations

import asyncio
import base64
import os
from pathlib import Path

from maibot_sdk import API, HookHandler, MaiBotPlugin, Tool
from maibot_sdk.config_widgets import ConfigWidget

from .cache_store import CacheStore
from .config_models import Config
from .detection import LinkTarget, detect_links
from .ecosystem import ChatIdentity, EcosystemMixin
from .extractors import EXTRACTORS, bilibili, github, wechat, x_twitter
from .extractors.generic import extract as generic_extract
from .extractors.generic import xiaoheihe
from .models import NormalizedDoc
from .network import Network, SourceError
from .processors.language import translate
from .processors.summarizer import summarize
from .renderer.render import render_cards
from .router import RequestRouter


def envelope(data=None, error=""):
    return {
        "schema_version": 1,
        "success": not bool(error),
        "data": data,
        "error": error,
        "content": error or str(data or ""),
    }


class Plugin(EcosystemMixin, MaiBotPlugin):
    config_model = Config
    config_widgets = [
        ConfigWidget(id="clear_cache", kind="action", label="一键清空磁盘缓存"),
        ConfigWidget(id="check_sources", kind="action", label="一键源连通检查"),
    ]

    def __init__(self):
        super().__init__()
        self.init_scope()
        self.cache = None
        self.network = None
        self.router = None
        self.tasks: set[asyncio.Task] = set()
        self.health = {}
        self._extract_lock = asyncio.Semaphore(4)

    async def on_load(self):
        root = Path(self.ctx.paths.runtime_dir) / "cache"
        self.cache = CacheStore(
            root, self.config.limits.cache_minutes * 60, self.config.limits.cache_megabytes * 1024 * 1024
        )
        self.router = RequestRouter(
            group_dedupe_seconds=self.config.limits.dedupe_seconds,
            cooldown_seconds=self.config.limits.cooldown_seconds,
            interval_seconds=self.config.limits.interval_seconds,
            circuit_seconds=self.config.limits.circuit_seconds,
        )
        self.network = Network(self.router, timeout=self.config.limits.timeout_seconds)
        self._extract_lock = asyncio.Semaphore(self.config.limits.max_parallel)

    async def on_unload(self):
        for task in list(self.tasks):
            task.cancel()
        if self.network:
            await self.network.client.aclose()

    def _text(self, message):
        value = (message or {}).get("processed_plain_text") or ""
        return str(value)[:24000]

    async def _target_for(self, value):
        targets = detect_links(value, allow_cv=self.config.sources.allow_cv)
        return targets[: self.config.limits.max_links]

    async def _fetch_target(self, target: LinkTarget) -> NormalizedDoc:
        cached = self.cache.get_doc(target.doc_id)
        if cached:
            return cached
        if target.platform not in self.config.sources.enabled_platforms:
            raise SourceError("platform_disabled")
        async with self._extract_lock:
            cached = self.cache.get_doc(target.doc_id)
            if cached:
                return cached
            doc = await self._extract_uncached(target)
            self.cache.put_doc(doc)
            return doc

    async def _extract_uncached(self, target):
        if target.platform == "github":
            token = (
                os.environ.get(self.config.sources.github_token_env, "")
                if self.config.sources.github_token_env
                else ""
            )
            return await github.extract(
                target,
                self.network,
                base=self.config.sources.github_sources[0],
                token=token,
                comments=self.config.sources.max_comments,
            )
        if target.platform == "bilibili":
            return await bilibili.extract(target, self.network, comments=self.config.sources.max_comments)
        if target.platform == "x_twitter":
            for source in self.config.sources.twitter_sources:
                if source == "fxtwitter":
                    try:
                        return await x_twitter.extract(target, self.network, "fxtwitter")
                    except (SourceError, OSError, TimeoutError):
                        continue
                if source == "vxtwitter":
                    return await x_twitter.extract(target, self.network, "vxtwitter")
            raise SourceError("twitter_unavailable")
        if target.platform == "wechat":
            return await wechat.extract(target, self.network)
        if target.platform == "xiaoheihe":
            return await xiaoheihe(target, self.network)
        if target.platform == "coolapk":
            return await generic_extract(
                target, self.network, platform="coolapk", selectors="article, main, body"
            )
        if target.platform == "generic":
            return await generic_extract(target, self.network)
        module = EXTRACTORS.get(target.platform)
        if module and hasattr(module, "extract"):
            return await module.extract(target, self.network)
        return await generic_extract(target, self.network)

    def _public_doc(self, doc):
        value = doc.to_dict()
        value["text"] = value["text"][:30000]
        value["blocks"] = value["blocks"][:200]
        value["media"] = value["media"][: self.config.sources.max_media_items]
        value["comments"] = value["comments"][: self.config.sources.max_comments]
        return value

    @Tool(
        "extract_link",
        description="提取链接、裸 BV/AV/CV 或 QQ 分享卡中的结构化正文、元数据和热评。长文返回摘要、doc_id 与分页信息。",
        parameters={"url_or_id": {"type": "string"}},
        visibility="visible",
    )
    async def tool_extract(self, url_or_id, **kwargs):
        chat = ChatIdentity.from_message(kwargs.get("message") or kwargs)
        if not await self.in_scope(chat):
            return envelope(error="当前会话不在插件生效范围")
        targets = await self._target_for(str(url_or_id))
        if not targets:
            return envelope(error="未识别到受支持链接")
        try:
            doc = await self._fetch_target(targets[0])
            text = await summarize(
                self, doc, self.config.model.llm_summary_threshold, translate=self.config.bot.translate
            )
            data = self._public_doc(doc)
            data["text"] = text
            data["full_text"] = doc.text if len(doc.text) <= self.config.model.llm_summary_threshold else ""
            data["word_count"] = len(doc.text)
            data["page_count"] = max(
                1, (len(doc.text) + self.config.model.page_chars - 1) // self.config.model.page_chars
            )
            data["has_more"] = bool(data["full_text"] == "")
            return envelope(data)
        except (SourceError, OSError, TimeoutError) as exc:
            return envelope(error=str(exc))

    @Tool(
        "inspect_extracted_doc",
        description="分页或关键词精读已提取文档；image_mode 可用 grid/detail。",
        parameters={
            "doc_id": {"type": "string"},
            "page": {"type": "integer", "default": 0},
            "keyword": {"type": "string", "default": ""},
            "image_mode": {"type": "string", "enum": ["none", "grid", "detail"], "default": "none"},
            "image_indices": {"type": "array", "items": {"type": "integer"}, "default": []},
        },
        visibility="visible",
    )
    async def tool_inspect(self, doc_id, page=0, keyword="", image_mode="none", image_indices=None, **kwargs):
        chat = ChatIdentity.from_message(kwargs.get("message") or kwargs)
        if not await self.in_scope(chat):
            return envelope(error="当前会话不在插件生效范围")
        doc = self.cache.get_doc(str(doc_id))
        if not doc:
            return envelope(error="文档缓存不存在或已过期")
        if keyword:
            position = doc.text.casefold().find(str(keyword).casefold())
            if position < 0:
                return envelope({"doc_id": doc.doc_id, "matches": []})
            start = max(0, position - 500)
            return envelope(
                {
                    "doc_id": doc.doc_id,
                    "keyword": keyword,
                    "context": doc.text[start : position + len(keyword) + 1200],
                }
            )
        pages = [
            doc.text[i : i + self.config.model.page_chars]
            for i in range(0, len(doc.text), self.config.model.page_chars)
        ] or [""]
        result = {
            "doc_id": doc.doc_id,
            "page": max(1, int(page or 1)),
            "pages": len(pages),
            "text": pages[max(0, min(len(pages) - 1, int(page or 1) - 1))],
        }
        if image_mode != "none":
            result["images"] = [item.url for item in doc.media]
        return envelope(result)

    @API("extract", public=True, version="1")
    async def api_extract(self, url, **kwargs):
        targets = await self._target_for(str(url))
        if not targets:
            return envelope(error="未识别链接")
        try:
            return envelope(self._public_doc(await self._fetch_target(targets[0])))
        except (SourceError, OSError, TimeoutError) as exc:
            return envelope(error=str(exc))

    @HookHandler("chat.receive.after_process")
    async def passive_extract(self, message=None, **kwargs):
        if not self.config.enabled or not self.config.bot.enabled:
            return {"action": "continue"}
        chat = ChatIdentity.from_message(message or kwargs)
        if chat.platform != "qq" or not chat.group_id or not await self.in_scope(chat):
            return {"action": "continue"}
        targets = await self._target_for(self._text(message))
        if not targets or self.router.cooling(chat.anchor):
            return {"action": "continue"}
        if any(self.router.duplicate(chat.anchor, target.doc_id) for target in targets):
            return {"action": "continue"}
        task = asyncio.create_task(self._passive_send(targets[0], chat))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return {"action": "abort"}

    async def _passive_send(self, target, chat):
        try:
            doc = await self._fetch_target(target)
            summary = await summarize(self, doc, self.config.bot.card_summary_threshold)
            summary = await translate(self, summary, enabled=self.config.bot.translate)
            paths = await render_cards(
                self,
                doc,
                chars=self.config.model.page_chars,
                max_pages=self.config.bot.max_pages,
                summary=summary if len(doc.text) > self.config.bot.card_summary_threshold else "",
            )
            opened = await self.ctx.chat.open_session(
                "qq", "group", group_id=chat.group_id, account_id=chat.account_id, scope=chat.scope
            )
            stream_id = str(
                (opened or {}).get("stream_id")
                or (opened or {}).get("stream", {}).get("stream_id")
                or chat.stream_id
            )
            if not stream_id:
                return
            for path in paths:
                data = base64.b64encode(path.read_bytes()).decode()
                await self.ctx.send.image(
                    data, stream_id, storage_message=False, sync_to_maisaka_history=False
                )
            if doc.media and self.config.bot.layout != "all_direct":
                nodes = [
                    {
                        "nickname": doc.author or "原文配图",
                        "segments": [
                            {
                                "type": "image",
                                "content": base64.b64encode(
                                    (await self._download_media(item.url)).read_bytes()
                                ).decode(),
                            }
                        ],
                    }
                    for item in doc.media[: self.config.sources.max_media_items]
                ]
                if nodes:
                    await self.ctx.send.forward(
                        nodes, stream_id, storage_message=False, sync_to_maisaka_history=False
                    )
            await self._ingest_shared(doc, chat)
        except Exception as exc:
            self.ctx.logger.warning("静默深读发送失败：%s", type(exc).__name__)

    async def _download_media(self, url):
        payload = await self.network.fetch("media", url, limit=8_000_000)
        path = self.cache.root / "media" / (str(abs(hash(url))) + ".bin")
        path.write_bytes(payload.body)
        return path

    async def _ingest_shared(self, doc, chat):
        if not self.config.insights_enabled:
            return
        await self.ctx.api.get("zeyr.mai-insights.ingest_shared_link", version="1")
        await self.ctx.api.call(
            "zeyr.mai-insights.ingest_shared_link",
            version="1",
            origin_kind="group_shared_link",
            source_group=chat.anchor,
            shared_by={"user_id": chat.user_id, "nickname": chat.nickname},
            origin_platform=doc.platform,
            author=doc.author,
            title=doc.title,
            summary=doc.summary or doc.text[:1000],
            url=doc.url,
        )

    async def on_config_widget_action(self, action_id):
        if action_id == "clear_cache" and self.cache:
            self.cache.clear()
        elif action_id == "check_sources":
            self.health = {}
            for platform, url in (
                ("github", "https://api.github.com"),
                ("x_twitter", "https://api.fxtwitter.com"),
                ("bilibili", "https://api.bilibili.com"),
            ):
                try:
                    await self.network.fetch(platform, url, resolve_only=True)
                    self.health[platform] = True
                except Exception:
                    self.health[platform] = False
        else:
            await super().on_config_widget_action(action_id)


def create_plugin():
    return Plugin()
