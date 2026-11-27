from __future__ import annotations

import asyncio
import os
import re
from functools import partial
from urllib.parse import urlsplit

from .detection import detect_links, identify_platform, weibo_article_id
from .extractors import bilibili, coolapk, external, github, web_platforms, wechat, weibo, x_twitter
from .extractors.generic import xiaoheihe
from .network import SourceError, public_url

SHORT_HOSTS = {
    "b23.tv",
    "bili2233.cn",
    "xhslink.com",
    "xhslink.cn",
    "t.cn",
    "v.douyin.com",
    "xiaoheihe.cn",
    "www.xiaoheihe.cn",
}
PATHS = {
    "bilibili": r"/(?:video/[^/]+|read/(?:cv[0-9]+|mobile)|opus/[0-9]+|bangumi/play/(?:ep|ss)[0-9]+|[0-9]+)(?:/|$)",
    "github": r"/[^/]+/[^/]+(?:/(?:issues|pulls?|releases)(?:/.*)?|/(?:blob|tree)/.+/README[^/]*|)$",
    "x_twitter": r"/[^/]+/status/[0-9]+(?:/|$)",
    "wechat": r"/s(?:/|$)",
    "coolapk": r"/feed/[0-9]+$",
    "xiaoheihe": r"/(?:a/[^/]+|.*(?:/link/|/web/share)[^/]*)$",
    "xiaohongshu": r"/(?:explore|discovery/item|user/profile)/[^/]+",
    "weibo": r"/(?:status/[^/]+|detail/[^/]+|[0-9]+/[^/]+|ttarticle(?:/|$))",
    "douyin": r"/(?:video|note|share/video|share/note)/[0-9]+",
    "zhihu": r"/(?:question|answer|p|pin)/[0-9]+",
    "forum": r"/(?:read\.php|tucao\.php|p/[0-9]+|group/topic/[0-9]+|subject/[0-9]+)",
}


def supported(target):
    parts = urlsplit(target.url)
    if parts.hostname == "card.weibo.com":
        return bool(weibo_article_id(target.url))
    if parts.path != "/" and parts.hostname in SHORT_HOSTS and target.platform != "xiaoheihe":
        return True
    pattern = PATHS.get(target.platform)
    return bool(pattern and re.match(pattern, parts.path, re.I)) or (
        target.platform == "douyin" and bool(re.search(r"(?:^|&)modal_id=[0-9]+(?:&|$)", parts.query))
    )


def is_short(target):
    parts = urlsplit(target.url)
    return parts.hostname in SHORT_HOSTS and (target.platform != "xiaoheihe" or parts.path.startswith("/a/"))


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
            if target.platform in self.sources.enabled_platforms and supported(target)
        ]

    async def resolve(self, target):
        if not is_short(target):
            return target
        cached = await asyncio.to_thread(self.cache.read, "aliases", target.doc_id, "txt")
        if cached:
            targets = self.matches(cached.decode())
            if targets and targets[0].platform == target.platform:
                return targets[0]
        try:
            payload = await self.network.fetch(
                target.platform,
                target.url,
                resolve_only=True,
                allowed=lambda host: identify_platform(f"https://{host}") == target.platform,
            )
        except (SourceError, OSError, TimeoutError):
            if self.sources.external_url:
                return target
            raise
        matches = self.matches(payload.url)
        if not matches or matches[0].doc_id == target.doc_id or is_short(matches[0]):
            if self.sources.external_url:
                return target
            raise SourceError("shortlink_unresolved")
        if target.platform != "xiaohongshu":
            await asyncio.to_thread(
                self.cache.write, "aliases", target.doc_id, "txt", public_url(matches[0].url).encode()
            )
        return matches[0]

    async def get(self, target, *, resolved=False):
        if target.platform not in self.sources.enabled_platforms:
            raise SourceError("platform_disabled")
        async with asyncio.timeout(self.limits.timeout_seconds * 3):
            async with self.slots:
                if not resolved:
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
        external_operation = partial(
            external.extract,
            target,
            net,
            sources.external_url,
            os.environ.get(sources.external_token_env, ""),
        )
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
                elif source == "vxbilibili":
                    yield source, partial(bilibili.mirror, target, net)
                elif sources.external_url:
                    yield source, external_operation
        elif platform == "x_twitter":
            for source in sources.twitter_sources:
                if source != "external":
                    yield source, partial(x_twitter.extract, target, net, source)
                elif sources.external_url:
                    yield source, external_operation
        elif platform == "wechat":
            yield "official", partial(wechat.extract, target, net)
        elif platform == "xiaoheihe":
            yield "official", partial(xiaoheihe, target, net)
            if sources.external_url:
                yield "external", external_operation
        elif platform == "coolapk":
            for source in sources.coolapk_sources:
                if source != "external":
                    yield source, partial(coolapk.extract, target, net, source, comments)
                elif sources.external_url:
                    yield source, external_operation
        elif platform == "zhihu":
            for source in sources.zhihu_sources:
                if source != "external":
                    yield source, partial(web_platforms.zhihu, target, net, source)
                elif sources.external_url:
                    yield source, external_operation
        elif platform in {"xiaohongshu", "weibo", "douyin", "forum"}:
            extractor = weibo.extract if platform == "weibo" else getattr(web_platforms, platform)
            yield "official", partial(extractor, target, net)
            if sources.external_url:
                yield "external", external_operation

    async def extract(self, target):
        partial_doc = None
        for source, operation in self.operations(target):
            try:
                doc = await self.router.run(f"{target.platform}:{source}", operation)
                if not doc.metadata.get("partial"):
                    return doc
                if partial_doc is None:
                    partial_doc = doc
            except (RuntimeError, OSError, TimeoutError, TypeError, AttributeError, ValueError):
                continue
        if partial_doc is not None:
            return partial_doc
        raise SourceError("content_unavailable")
