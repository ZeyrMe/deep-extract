from __future__ import annotations

import asyncio
import os
import re
from collections import OrderedDict
from functools import partial
from urllib.parse import urlsplit

from .detection import detect_links, identify_platform, weibo_article_id
from .extractors import bilibili, coolapk, external, github, web_platforms, wechat, weibo, x_twitter
from .extractors.generic import xiaoheihe
from .network import SourceError, failure_code, public_url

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
    "github": r"/[^/]+/[^/]+(?:/(?:issues|pulls?|releases)(?:/.*)?|/blob/[^/]+/.+|/tree/.+/README[^/]*|)$",
    "x_twitter": r"/[^/]+/status/[0-9]+(?:/|$)",
    "wechat": r"/s(?:/|$)",
    "coolapk": r"/feed/[0-9]+$",
    "xiaoheihe": r"/(?:a/[^/]+|.*(?:/link/|/web/share)[^/]*)$",
    "xiaohongshu": r"/(?:explore|discovery/item|user/profile)/[^/]+",
    "weibo": r"/(?:status/[^/]+|detail/[^/]+|[0-9]+/[^/]+|ttarticle(?:/|$))",
    "douyin": r"/(?:video|note|share/video|share/note)/[0-9]+",
    "zhihu": r"/(?:question|answer|p|pin)/[0-9]+",
    "nga": r"/(?:read\.php|tucao\.php)",
    "tieba": r"/p/[0-9]+",
    "douban": r"/(?:group/topic/[0-9]+|subject/[0-9]+|review/[0-9]+|note/[0-9]+)",
}


def _kind_allowed(target, kinds) -> bool:
    if kinds is None:
        return True
    parts = urlsplit(target.url)
    host = (parts.hostname or "").lower()
    path = parts.path
    if target.platform == "bilibili":
        if host in {"b23.tv", "bili2233.cn"}:
            return any(
                (
                    kinds.bilibili_video,
                    kinds.bilibili_cv,
                    kinds.bilibili_dynamic,
                    kinds.bilibili_bangumi,
                )
            )
        if path.startswith("/video/"):
            return kinds.bilibili_video
        if path.startswith("/read/"):
            return kinds.bilibili_cv
        if path.startswith("/bangumi/"):
            return kinds.bilibili_bangumi
        if path.startswith("/opus/") or host == "t.bilibili.com" or re.fullmatch(r"/[0-9]+/?", path):
            return kinds.bilibili_dynamic
    if target.platform == "github":
        route = [item for item in path.strip("/").split("/")[2:] if item]
        if not route or route[0] in {"blob", "tree"}:
            return kinds.github_repo
        if route[0] in {"issues", "pulls", "pull", "releases"} and len(route) == 1:
            return kinds.github_list
        if route[0] == "releases":
            return kinds.github_release
        if route[0] in {"issues", "pull"}:
            if target.floor_target and not kinds.github_floor:
                return False
            return kinds.github_issue_pr
    return True


def supported(target, kinds=None):
    parts = urlsplit(target.url)
    if parts.hostname == "card.weibo.com":
        return bool(weibo_article_id(target.url))
    if parts.path != "/" and parts.hostname in SHORT_HOSTS and target.platform != "xiaoheihe":
        return _kind_allowed(target, kinds)
    pattern = PATHS.get(target.platform)
    matched = bool(pattern and re.match(pattern, parts.path, re.I)) or (
        target.platform == "douyin" and bool(re.search(r"(?:^|&)modal_id=[0-9]+(?:&|$)", parts.query))
    )
    return matched and _kind_allowed(target, kinds)


def is_short(target):
    parts = urlsplit(target.url)
    return parts.hostname in SHORT_HOSTS and (target.platform != "xiaoheihe" or parts.path.startswith("/a/"))


class ExtractionService:
    def __init__(self, sources, limits, router, network, cache, kinds=None, logger=None, fetch_page=None):
        self.sources = sources
        self.limits = limits
        self.router = router
        self.network = network
        self.cache = cache
        self.kinds = kinds if kinds is not None else getattr(sources, "kinds", None)
        self.slots = asyncio.Semaphore(limits.max_parallel)
        self.pending: dict[str, asyncio.Task] = {}
        self.diagnostics: OrderedDict[str, tuple] = OrderedDict()
        self.logger = logger
        self.fetch_page = fetch_page
        self.closed = False

    def matches(self, value):
        kinds = self.kinds
        allow_cv = self.sources.allow_cv and (kinds.bilibili_cv if kinds else True)
        allow_bare_bv = kinds.bilibili_bare_bv if kinds else True
        allow_bare_av = kinds.bilibili_bare_av if kinds else True
        allow_floor = kinds.floor_anchor if kinds else True
        return [
            target
            for target in detect_links(
                value,
                allow_cv=allow_cv,
                allow_bare_bv=allow_bare_bv,
                allow_bare_av=allow_bare_av,
                allow_floor=allow_floor,
            )
            if (target.platform == "generic" and self.fetch_page)
            or (target.platform in self.sources.enabled_platforms and supported(target, kinds=kinds))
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
        if (
            not matches
            or matches[0].platform != target.platform
            or matches[0].doc_id == target.doc_id
            or is_short(matches[0])
        ):
            if self.sources.external_url:
                return target
            raise SourceError("shortlink_unresolved")
        if target.platform != "xiaohongshu":
            await asyncio.to_thread(
                self.cache.write, "aliases", target.doc_id, "txt", public_url(matches[0].url).encode()
            )
        return matches[0]

    async def get(self, target, *, resolved=False, web_scope=None):
        if self.closed:
            raise SourceError("plugin_disabled")
        if target.platform == "generic":
            if not self.fetch_page or web_scope is None:
                raise SourceError("unsupported_link")
        elif target.platform not in self.sources.enabled_platforms:
            raise SourceError("platform_disabled")
        async with asyncio.timeout(self.limits.timeout_seconds * 3):
            if not resolved:
                target = await self.resolve(target)
            if self.closed:
                raise SourceError("plugin_disabled")
            task = self.pending.get(target.doc_id)
            if task is None:
                task = asyncio.create_task(self._get_doc(target, web_scope))
                self.pending[target.doc_id] = task
                task.add_done_callback(partial(self._finished, target.doc_id))
            # One cancelled caller must not cancel extraction for the other waiters.
            return await asyncio.shield(task)

    def _finished(self, doc_id, task):
        if self.pending.get(doc_id) is task:
            self.pending.pop(doc_id, None)
        if not task.cancelled():
            task.exception()

    async def close(self):
        self.closed = True
        tasks = list(self.pending.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _get_doc(self, target, web_scope):
        async with asyncio.timeout(self.limits.timeout_seconds * 3):
            async with self.slots:
                cached = await asyncio.to_thread(self.cache.get_doc, target.doc_id)
                if cached:
                    return cached
                if target.platform == "generic":
                    doc = await self.router.run(
                        "generic:better-search", partial(self.fetch_page, target, web_scope)
                    )
                else:
                    doc = await self.extract(target)
                doc.url = public_url(doc.url)
                doc.canonical_url = public_url(doc.canonical_url)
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
        kinds = self.kinds
        net = self.network
        comments = sources.max_comments if (not kinds or kinds.comments) else 0
        include_quote = kinds.quote_repost if kinds else True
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
                    partial(
                        github.extract,
                        target,
                        net,
                        base=source,
                        token=token,
                        comments=comments,
                        cache=self.cache,
                    ),
                )
        elif platform == "bilibili":
            sessdata = os.environ.get(getattr(sources, "bilibili_sessdata_env", "") or "", "")
            ai_summary = kinds.bilibili_ai_summary if kinds else True
            subtitle = kinds.bilibili_subtitle if kinds else True
            for source in sources.bilibili_sources:
                if source == "official":
                    yield (
                        source,
                        partial(
                            bilibili.extract,
                            target,
                            net,
                            comments=comments,
                            sessdata=sessdata,
                            ai_summary=ai_summary,
                            subtitle=subtitle,
                        ),
                    )
                elif source == "vxbilibili":
                    yield source, partial(bilibili.mirror, target, net)
                elif sources.external_url:
                    yield source, external_operation
        elif platform == "x_twitter":
            for source in sources.twitter_sources:
                if source != "external":
                    yield source, partial(x_twitter.extract, target, net, source, include_quote=include_quote)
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
        elif platform == "weibo":
            yield "official", partial(weibo.extract, target, net, include_quote=include_quote)
            if sources.external_url:
                yield "external", external_operation
        elif platform in {"xiaohongshu", "douyin", "nga", "tieba", "douban"}:
            extractor = getattr(web_platforms, platform)
            yield "official", partial(extractor, target, net)
            if sources.external_url:
                yield "external", external_operation

    async def extract(self, target):
        partial_doc = None
        attempts = []
        for source, operation in self.operations(target):
            try:
                doc = await self.router.run(f"{target.platform}:{source}", operation)
                if not doc.metadata.get("partial"):
                    self.diagnostics.pop(target.doc_id, None)
                    return doc
                if partial_doc is None:
                    partial_doc = doc
                code = "partial_content"
            except (RuntimeError, OSError, TimeoutError, TypeError, AttributeError, ValueError) as exc:
                code = failure_code(exc)
            label = urlsplit(source).hostname if "://" in source else source
            attempts.append((label or "configured_source", code))
            if self.logger is not None:
                self.logger.warning(
                    "深读源失败 platform=%s key=%s source=%s stage=extract reason=%s",
                    target.platform,
                    target.doc_id,
                    label,
                    code,
                )
        self.diagnostics[target.doc_id] = tuple(attempts)
        self.diagnostics.move_to_end(target.doc_id)
        while len(self.diagnostics) > 128:
            self.diagnostics.popitem(last=False)
        if partial_doc is not None:
            return partial_doc
        priority = [
            "repository_not_public",
            "floor_unavailable",
            "verification_required",
            "login_required",
            "content_removed",
            "upstream_404",
            "upstream_410",
            "upstream_403",
            "upstream_429",
        ]
        codes = [code for _, code in attempts]
        code = next((item for item in priority if item in codes), codes[0] if codes else "source_unavailable")
        raise SourceError(code, attempts=attempts)
