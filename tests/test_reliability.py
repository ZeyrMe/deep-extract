import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from deep_extract.bot import ShareIdentity
from deep_extract.cache_store import CacheStore
from deep_extract.config_models import Config
from deep_extract.detection import detect_links
from deep_extract.extractors import wechat
from deep_extract.models import NormalizedDoc
from deep_extract.network import MOBILE_USER_AGENT, Payload, SourceError, failure_code
from deep_extract.plugin import Plugin
from deep_extract.router import RequestRouter
from deep_extract.service import ExtractionService


def target(url="https://github.com/owner/repo"):
    return detect_links(url)[0]


def document(value=None):
    value = value or target()
    return NormalizedDoc(value.doc_id, value.platform, value.url, value.canonical_url, text="Public body")


def service_for(tmp_path, *, config=None, network=None):
    config = config or Config()
    return ExtractionService(
        config.sources,
        config.limits,
        RequestRouter(interval_seconds=0),
        network or SimpleNamespace(),
        CacheStore(tmp_path),
        kinds=config.kinds,
        logger=Mock(),
    )


@pytest.mark.parametrize(
    "first,second",
    [
        ("https://fixupx.com/a/status/20?ref=one", "https://x.com/b/status/20/video/1"),
        ("https://mobile.twitter.com/a/status/20", "https://www.fixvx.com/a/status/20"),
        ("https://m.bilibili.com/video/av2?share=1", "https://vxbilibili.com/video/BV1xx411c7mD?p=1"),
        ("https://www.bilibili.com/read/cv12", "https://www.bilibili.com/read/mobile?id=12&from=share"),
        ("https://t.bilibili.com/123?share=one", "https://www.bilibili.com/opus/123"),
        ("https://www.coolapk1s.com/feed/42?share=1", "https://www.coolapk.com/feed/42?share=2"),
        (
            "https://www.xiaohongshu.com/explore/abc?xsec_token=first",
            "https://www.xiaohongshu.com/discovery/item/abc?xsec_token=second",
        ),
        ("https://www.douyin.com/note/42?share=one", "https://www.iesdouyin.com/share/note/42"),
        ("https://www.douyin.com/?modal_id=42", "https://www.douyin.com/video/42"),
        ("https://www.fxzhihu.com/question/1/answer/2?utm_source=one", "https://www.zhihu.com/answer/2"),
        (
            "https://mp.weixin.qq.com/s/article?scene=1",
            "https://mp.weixin.qq.com/s/article?scene=2#wechat_redirect",
        ),
        (
            "https://mp.weixin.qq.com/s?__biz=account&mid=123&idx=1&sn=first",
            "https://mp.weixin.qq.com/s?sn=second&mid=123&__biz=account",
        ),
        ("https://bbs.nga.cn/read.php?tid=12&page=1", "https://ngabbs.com/read.php?tid=12&from=share"),
        ("https://tieba.baidu.com/p/12?share=one", "https://tieba.baidu.com/p/12?pn=2"),
        ("https://www.douban.com/group/topic/12?share=one", "https://m.douban.com/group/topic/12?share=two"),
        (
            "https://api.xiaoheihe.cn/v3/bbs/app/api/web/share?link_id=12",
            "https://www.xiaoheihe.cn/app/bbs/link/12",
        ),
        ("https://github.com/OWNER/Repo?tab=readme", "https://github.com/owner/repo"),
    ],
)
def test_equivalent_resources_share_versioned_content_key(first, second):
    assert target(first).doc_id == target(second).doc_id
    assert target(first).doc_id.startswith("v2_")


@pytest.mark.parametrize(
    "first,second",
    [
        ("https://www.bilibili.com/video/av2?p=1", "https://www.bilibili.com/video/av2?p=2"),
        ("https://github.com/a/b/releases/tag/V1", "https://github.com/a/b/releases/tag/v1"),
        ("https://github.com/a/b/blob/Main/README.md", "https://github.com/a/b/blob/main/README.md"),
        ("https://github.com/a/b/issues/1", "https://github.com/a/b/issues/1#issuecomment-2"),
        ("https://www.zhihu.com/question/1/answer/2", "https://www.zhihu.com/question/1/answer/3"),
        ("https://bbs.nga.cn/read.php?tid=1&pid=2", "https://bbs.nga.cn/read.php?tid=1&pid=3"),
        ("https://tieba.baidu.com/p/1", "https://tieba.baidu.com/p/1?pid=2"),
        ("https://movie.douban.com/subject/1", "https://book.douban.com/subject/1"),
        ("https://mp.weixin.qq.com/s?__biz=a&mid=1&idx=1", "https://mp.weixin.qq.com/s?__biz=a&mid=1&idx=2"),
        ("https://www.xiaohongshu.com/user/profile/abc", "https://www.xiaohongshu.com/explore/abc"),
    ],
)
def test_distinct_resources_keep_distinct_keys(first, second):
    assert target(first).doc_id != target(second).doc_id


def test_unknown_mirror_lookalikes_are_not_normalized():
    assert target("https://fixupx.com.attacker.example/a/status/20").platform == "generic"
    assert target("https://unverified-mirror.example/a/status/20").platform == "generic"


def test_ignored_floor_is_ignored_in_content_key():
    url = "https://github.com/a/b/issues/1"
    assert detect_links(url + "#issuecomment-2", allow_floor=False)[0].doc_id == target(url).doc_id


def test_special_x_path_and_forum_pagination_normalize_before_fetch():
    assert target("https://fixupx.com/i/web/status/20").doc_id == target("https://x.com/a/status/20").doc_id
    assert target("https://fixupx.com/i/web/status/20").url.endswith("/i/status/20")
    assert "pn=" not in target("https://tieba.baidu.com/p/1?pn=2").url
    assert "pn=2" in target("https://tieba.baidu.com/p/1?pn=2#post-3").url


def test_long_numeric_parameters_do_not_raise_during_detection():
    assert target("https://www.douyin.com/video/" + "1" * 5000).platform == "douyin"
    assert target("https://www.bilibili.com/video/av2?p=" + "9" * 5000).platform == "bilibili"


def test_pid_only_forum_links_never_collapse_when_floor_detection_disabled():
    first = detect_links("https://bbs.nga.cn/read.php?pid=1", allow_floor=False)[0]
    second = detect_links("https://bbs.nga.cn/read.php?pid=2", allow_floor=False)[0]
    assert first.doc_id != second.doc_id


@pytest.mark.asyncio
async def test_shortlink_and_direct_link_share_extraction_and_cache(tmp_path):
    destination = "https://www.bilibili.com/video/av2?share=resolved"
    network = SimpleNamespace(fetch=AsyncMock(return_value=Payload(destination, b"", "")))
    service = service_for(tmp_path, network=network)
    value = target(destination)
    service.extract = AsyncMock(return_value=document(value))
    short = target("https://b23.tv/example")
    docs = await asyncio.gather(service.get(short), service.get(target("BV1xx411c7mD")))
    assert docs[0].doc_id == docs[1].doc_id == value.doc_id
    service.extract.assert_awaited_once()
    assert (await service.get(short)).doc_id == value.doc_id
    network.fetch.assert_awaited_once()
    await service.close()


@pytest.mark.asyncio
async def test_equivalent_inflight_extractions_share_work_and_cache(tmp_path):
    service = service_for(tmp_path)
    first = target("https://www.xiaohongshu.com/explore/abc?xsec_token=first")
    second = target("https://www.xiaohongshu.com/discovery/item/abc?xsec_token=second")
    started, release = asyncio.Event(), asyncio.Event()

    async def extract(value):
        started.set()
        await release.wait()
        return document(value)

    service.extract = AsyncMock(side_effect=extract)
    one = asyncio.create_task(service.get(first))
    await started.wait()
    two = asyncio.create_task(service.get(second))
    release.set()
    docs = await asyncio.gather(one, two)
    assert docs[0] is docs[1]
    assert service.extract.await_count == 1
    assert await service.get(second) == docs[0]
    assert service.extract.await_count == 1
    assert "xsec_token" not in service.cache.get_doc(first.doc_id).url
    await service.close()


@pytest.mark.asyncio
async def test_cancelled_waiter_does_not_cancel_shared_extraction(tmp_path):
    service = service_for(tmp_path)
    started, release = asyncio.Event(), asyncio.Event()

    async def extract(value):
        started.set()
        await release.wait()
        return document(value)

    service.extract = AsyncMock(side_effect=extract)
    cancelled = asyncio.create_task(service.get(target()))
    await started.wait()
    survivor = asyncio.create_task(service.get(target()))
    cancelled.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled
    release.set()
    assert (await survivor).text == "Public body"
    assert service.extract.await_count == 1
    await service.close()


@pytest.mark.asyncio
async def test_failed_extraction_can_retry_and_close_cancels_pending_work(tmp_path):
    service = service_for(tmp_path)
    service.extract = AsyncMock(side_effect=[SourceError("verification_required"), document()])
    with pytest.raises(SourceError, match="verification_required"):
        await service.get(target())
    assert (await service.get(target())).text
    assert service.extract.await_count == 2
    await service.close()
    assert not service.pending


@pytest.mark.asyncio
async def test_shared_failure_is_not_cached_and_next_request_retries(tmp_path):
    service = service_for(tmp_path)
    started, release = asyncio.Event(), asyncio.Event()

    async def fail(value):
        started.set()
        await release.wait()
        raise SourceError("verification_required")

    service.extract = AsyncMock(side_effect=fail)
    first = asyncio.create_task(service.get(target()))
    await started.wait()
    second = asyncio.create_task(service.get(target()))
    await asyncio.sleep(0)
    release.set()
    failures = await asyncio.gather(first, second, return_exceptions=True)
    assert all(isinstance(exc, SourceError) for exc in failures)
    assert service.extract.await_count == 1
    assert service.cache.get_doc(target().doc_id) is None
    service.extract.side_effect = None
    service.extract.return_value = document()
    assert (await service.get(target())).text
    assert service.extract.await_count == 2
    await service.close()


@pytest.mark.asyncio
async def test_unload_cancels_pending_work_and_rejects_new_requests(tmp_path):
    service = service_for(tmp_path)
    started = asyncio.Event()

    async def wait(value):
        started.set()
        await asyncio.Event().wait()

    service.extract = AsyncMock(side_effect=wait)
    waiter = asyncio.create_task(service.get(target()))
    await started.wait()
    await service.close()
    with pytest.raises(asyncio.CancelledError):
        await waiter
    assert not service.pending
    with pytest.raises(SourceError, match="plugin_disabled"):
        await service.get(target())


@pytest.mark.asyncio
async def test_new_content_keys_bypass_old_cache_without_deleting_it(tmp_path):
    service = service_for(tmp_path)
    old = document()
    old.doc_id = "old_doc"
    old.text = "Old representation"
    service.cache.put_doc(old)
    service.extract = AsyncMock(return_value=document())
    assert (await service.get(target())).text == "Public body"
    assert service.cache.get_doc("old_doc").text == "Old representation"
    service.extract.assert_awaited_once()
    await service.close()


def test_send_reservation_is_per_group_and_only_success_starts_window(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("deep_extract.router.time.monotonic", lambda: clock[0])
    router = RequestRouter(group_dedupe_seconds=180)
    key = target().doc_id
    assert router.claim("first", key) == "claimed"
    assert router.claim("first", key) == "pending"
    assert router.claim("second", key) == "claimed"
    router.release("first", key)
    assert router.claim("first", key) == "claimed"
    clock[0] = 120
    router.record_sent("first", key)
    router.release("first", key)
    assert router.claim("first", key) == "sent"
    clock[0] = 200
    router.record_sent("first", key)
    clock[0] = 301
    assert router.claim("first", key) == "claimed"


def share_plugin():
    plugin = Plugin()
    plugin._plugin_config_instance = Config(bot={"enabled": True})
    plugin._ctx = SimpleNamespace(logger=Mock(), send=SimpleNamespace(text=AsyncMock(return_value=True)))
    plugin.router = RequestRouter()
    plugin.service = SimpleNamespace(
        resolve=AsyncMock(side_effect=lambda value: value), get=AsyncMock(return_value=document())
    )
    plugin.ingest_shared = AsyncMock()
    plugin.send_doc = AsyncMock(return_value=True)
    return plugin


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["extract", "send"])
async def test_failed_share_releases_key_and_cooldown_for_retry(failure):
    plugin = share_plugin()
    chat = ShareIdentity(platform="qq", group_id="123", stream_id="group")
    if failure == "extract":
        plugin.service.get.side_effect = [SourceError("verification_required"), document()]
    else:
        plugin.send_doc.side_effect = [False, True]
    plugin.router.record_session(chat.stream_id)
    await plugin.process_share([target()], chat, True, None)
    assert not plugin.router.seen(chat.stream_id, target().doc_id)
    assert not plugin.router.cooling(chat.stream_id)
    assert not plugin.router._pending
    await plugin.process_share([target()], chat, True, None)
    assert plugin.router.seen(chat.stream_id, target().doc_id)
    assert plugin.service.get.await_count == 2


@pytest.mark.asyncio
async def test_parallel_same_group_shares_send_once_and_other_group_can_send():
    plugin = share_plugin()
    started, release = asyncio.Event(), asyncio.Event()

    async def send(*args):
        started.set()
        await release.wait()
        return True

    plugin.send_doc.side_effect = send
    chat = ShareIdentity(stream_id="first")
    first = asyncio.create_task(plugin.process_share([target()], chat, True, None))
    await started.wait()
    await plugin.process_share([target("https://github.com/OWNER/REPO?from=share")], chat, True, None)
    assert plugin.send_doc.await_count == 1
    release.set()
    await first
    await plugin.process_share([target()], ShareIdentity(stream_id="second"), True, None)
    assert plugin.send_doc.await_count == 2
    plugin.ctx.send.text.assert_not_awaited()


@pytest.mark.asyncio
async def test_insights_only_processing_does_not_suppress_later_card():
    plugin = share_plugin()
    chat = ShareIdentity(stream_id="first")
    await plugin.process_share([target()], chat, False, None)
    assert not plugin.router.seen(chat.stream_id, target().doc_id)
    await plugin.process_share([target()], chat, True, None)
    plugin.send_doc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cancelled_share_releases_reservation_and_cooldown():
    plugin = share_plugin()
    started = asyncio.Event()

    async def wait(*args):
        started.set()
        await asyncio.Event().wait()

    plugin.send_doc.side_effect = wait
    plugin.router.record_session("group")
    job = asyncio.create_task(plugin.process_share([target()], ShareIdentity(stream_id="group"), True, None))
    await started.wait()
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job
    assert not plugin.router._pending
    assert not plugin.router.seen("group", target().doc_id)
    assert not plugin.router.cooling("group")


@pytest.mark.asyncio
@pytest.mark.parametrize("layout", ["all_direct", "all_forward", "card_direct_attachments_forward"])
async def test_primary_receipt_survives_optional_failure(monkeypatch, layout):
    plugin = Plugin()
    plugin._plugin_config_instance = Config(bot={"layout": layout})
    plugin.router = RequestRouter()
    plugin._ctx = SimpleNamespace(
        send=SimpleNamespace(
            image=AsyncMock(side_effect=[True, False]),
            forward=AsyncMock(return_value=False),
            text=AsyncMock(return_value=False),
        )
    )
    plugin.send_video = AsyncMock(side_effect=ValueError("optional failure"))
    monkeypatch.setattr("deep_extract.bot.render_cards", AsyncMock(return_value=[b"one", b"two"]))
    assert await plugin.send_doc(document(), "group")
    assert plugin.router.seen("group", target().doc_id)


@pytest.mark.asyncio
async def test_no_successful_delivery_does_not_mark_document_sent(monkeypatch):
    plugin = Plugin()
    plugin._plugin_config_instance = Config()
    plugin.router = RequestRouter()
    plugin._ctx = SimpleNamespace(
        send=SimpleNamespace(
            hybrid=AsyncMock(return_value=False),
            text=AsyncMock(return_value=False),
        )
    )
    monkeypatch.setattr("deep_extract.bot.render_cards", AsyncMock(return_value=[]))
    assert not await plugin.send_doc(document(), "group")
    assert not plugin.router.seen("group", target().doc_id)


@pytest.mark.asyncio
async def test_wechat_captcha_retries_mobile_and_parses_real_article():
    value = target("https://mp.weixin.qq.com/s/article")
    network = SimpleNamespace(
        fetch=AsyncMock(
            side_effect=[
                Payload(
                    "https://mp.weixin.qq.com/mp/wappoc_appmsgcaptcha?poc_token=private",
                    b"captcha",
                    "text/html",
                ),
                Payload(
                    value.url,
                    '<h1 id="activity-name">Article</h1><div id="js_content"><p>Public body</p></div>'.encode(),
                    "text/html",
                ),
            ]
        )
    )
    doc = await wechat.extract(value, network)
    assert doc.text == "Public body" and not doc.metadata["partial"]
    assert network.fetch.await_count == 2
    assert network.fetch.await_args.kwargs["headers"]["User-Agent"] == MOBILE_USER_AGENT
    assert network.fetch.await_args.kwargs["limit"] == 8_000_000


@pytest.mark.asyncio
async def test_wechat_repeated_captcha_stays_failure_and_retries_are_bounded():
    network = SimpleNamespace(
        fetch=AsyncMock(
            return_value=Payload(
                "https://mp.weixin.qq.com/mp/wappoc_appmsgcaptcha",
                b"captcha",
                "text/html",
            )
        )
    )
    with pytest.raises(SourceError, match="verification_required"):
        await wechat.extract(target("https://mp.weixin.qq.com/s/article"), network)
    assert network.fetch.await_count == 2


@pytest.mark.asyncio
async def test_wechat_normal_article_does_not_make_extra_request():
    value = target("https://mp.weixin.qq.com/s/article")
    network = SimpleNamespace(
        fetch=AsyncMock(
            return_value=Payload(
                value.url,
                b'<div id="js_content"><p>Public body</p></div>',
                "text/html",
            )
        )
    )
    assert (await wechat.extract(value, network)).text == "Public body"
    network.fetch.assert_awaited_once()


@pytest.mark.asyncio
async def test_content_specific_failures_do_not_open_source_circuit():
    router = RequestRouter()
    for code in ["verification_required", "content_unavailable", "floor_unavailable", "javascript_required"]:
        operation = AsyncMock(side_effect=SourceError(code))
        for _ in range(3):
            with pytest.raises(SourceError, match=code):
                await router.run("wechat:official", operation)
    assert await router.run("wechat:official", AsyncMock(return_value="ok")) == "ok"


@pytest.mark.asyncio
async def test_per_source_diagnostics_preserve_reason_without_credentials(tmp_path):
    service = service_for(tmp_path)
    service.operations = lambda value: iter(
        [
            (
                "https://api.example/path?token=private",
                AsyncMock(side_effect=OSError("private transport info")),
            ),
            ("mirror", AsyncMock(side_effect=SourceError("verification_required"))),
        ]
    )
    with pytest.raises(SourceError, match="verification_required") as error:
        await service.extract(target())
    assert error.value.attempts == (("api.example", "upstream_network"), ("mirror", "verification_required"))
    assert "private" not in str(service.logger.mock_calls)
    assert service.diagnostics[target().doc_id] == error.value.attempts
    assert failure_code(ValueError("token=private")) == "parse_error"
    assert failure_code(SourceError("private_secret_value")) == "source_error"
    assert failure_code(RuntimeError("source_circuit_open")) == "source_circuit_open"


@pytest.mark.asyncio
async def test_health_distinguishes_transport_from_sample_extraction(tmp_path):
    config = Config(sources={"enabled_platforms": ["github", "wechat"]})
    network = SimpleNamespace(
        fetch=AsyncMock(return_value=Payload("https://example.org/", b"captcha", "text/html"))
    )
    service = service_for(tmp_path, config=config, network=network)
    service.operations = lambda value: iter(
        [
            ("https://api.github.com", AsyncMock(side_effect=SourceError("verification_required"))),
        ]
    )
    plugin = Plugin()
    plugin._plugin_config_instance = config
    plugin.network = network
    plugin.service = service
    await plugin.check_sources()
    assert "连通：可达" in plugin.health["GitHub（api.github.com）"]
    assert "访问验证" in plugin.health["GitHub（api.github.com）"]
    assert "正文：未检查" in plugin.health["微信公众号（官方）"]
