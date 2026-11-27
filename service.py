from __future__ import annotations

import asyncio
import os
from functools import partial
from urllib.parse import urlsplit

from .detection import detect_links, identify_platform
from .extractors import EXTRACTORS, bilibili, github, wechat, x_twitter
from .extractors.generic import extract as generic_extract
from .extractors.generic import xiaoheihe
from .network import SourceError

SHORT_HOSTS = {"b23.tv", "xhslink.com", "t.cn", "v.douyin.com"}


class ExtractionService:
    def __init__(self, sources, limits, router, network, cache):
        self.sources = sources
        self.limits = limits
        self.router = router
        self.network = network
        self.cache = cache
        self.slots = asyncio.Semaphore(limits.max_parallel)
        self.locks = [asyncio.Lock() for _ in range(64)]

    def matches(self, value):
        return [
            target
            for target in detect_links(value, allow_cv=self.sources.allow_cv)
            if target.platform in self.sources.enabled_platforms and target.platform != "generic"
        ]

    async def resolve(self, target):
        if urlsplit(target.url).hostname not in SHORT_HOSTS:
            return target
        cached = await asyncio.to_thread(self.cache.read, "aliases", target.doc_id, "txt")
        if cached:
            targets = self.matches(cached.decode())
            if targets and targets[0].platform == target.platform:
                return targets[0]
        payload = await self.network.fetch(
            target.platform,
            target.url,
            resolve_only=True,
            allowed=lambda host: identify_platform(f"https://{host}") == target.platform,
        )
        matches = self.matches(payload.url)
        if not matches or matches[0].doc_id == target.doc_id:
            raise SourceError("shortlink_unresolved")
        if target.platform != "xiaohongshu":
            await asyncio.to_thread(
                self.cache.write, "aliases", target.doc_id, "txt", matches[0].url.encode()
            )
        return matches[0]

    async def get(self, target):
        if target.platform not in self.sources.enabled_platforms:
            raise SourceError("platform_disabled")
        async with asyncio.timeout(self.limits.timeout_seconds * 3):
            async with self.slots:
                target = await self.resolve(target)
                lock = self.locks[int(target.doc_id[:4], 16) % len(self.locks)]
                async with lock:
                    cached = await asyncio.to_thread(self.cache.get_doc, target.doc_id)
                    if cached:
                        return cached
                    doc = await self.extract(target)
                    doc.text = doc.text[:200_000]
                    doc.title = doc.title[:400]
                    doc.blocks = doc.blocks[:300]
                    doc.media = doc.media[: self.sources.max_media_items]
                    doc.comments = doc.comments[: self.sources.max_comments]
                    await asyncio.to_thread(self.cache.put_doc, doc)
                    return doc

    def operations(self, target):
        platform = target.platform
        sources = self.sources
        net = self.network
        comments = sources.max_comments
        if platform == "github":
            token = os.environ.get(sources.github_token_env, "")
            for source in sources.github_sources:
                yield (
                    source,
                    partial(github.extract, target, net, base=source, token=token, comments=comments),
                )
        elif platform == "bilibili":
            for source in sources.bilibili_sources:
                if source == "official":
                    yield source, partial(bilibili.extract, target, net, comments=comments)
        elif platform == "x_twitter":
            for source in sources.twitter_sources:
                if source != "external":
                    yield source, partial(x_twitter.extract, target, net, source)
        elif platform == "wechat":
            yield "official", partial(wechat.extract, target, net)
        elif platform == "xiaoheihe":
            yield "official", partial(xiaoheihe, target, net)
        elif platform == "coolapk":
            yield "official", partial(generic_extract, target, net, selectors="article, main")
        elif module := EXTRACTORS.get(platform):
            yield "official", partial(module.extract, target, net)

    async def extract(self, target):
        for source, operation in self.operations(target):
            try:
                return await self.router.run(f"{target.platform}:{source}", operation)
            except (RuntimeError, OSError, TimeoutError, TypeError, AttributeError, ValueError):
                continue
        raise SourceError("content_unavailable")
