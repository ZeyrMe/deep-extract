import asyncio
import base64
import io
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from deep_extract.cache_store import CacheStore
from deep_extract.config_models import Config
from deep_extract.detection import detect_links
from deep_extract.models import NormalizedDoc
from deep_extract.plugin import Plugin
from deep_extract.renderer.paginator import CardBlock, paginate
from deep_extract.renderer.render import render_cards, split_tall
from deep_extract.renderer.templates import card
from deep_extract.router import RequestRouter
from deep_extract.runtime import optional_api
from deep_extract.service import ExtractionService
from maibot_sdk.capabilities.render import RenderCapability
from maibot_sdk.context import PluginContext
from PIL import Image


def inbound(text):
    return dict(
        platform="qq",
        session_id="qq-stream",
        account_id="bot",
        processed_plain_text=text,
        message_info={"group_info": {"group_id": "123"}, "user_info": {"user_id": "456"}},
    )


def configured_hook(config, *, call=None, open_session=None):
    plugin = Plugin()
    plugin._plugin_config_instance = config
    plugin._ctx = SimpleNamespace(
        api=SimpleNamespace(get=AsyncMock(return_value=call is not None), call=call),
        chat=SimpleNamespace(open_session=open_session or AsyncMock(return_value={"stream_id": "qq-stream"})),
    )
    plugin.router = RequestRouter(cooldown_seconds=config.limits.cooldown_seconds)
    plugin.service = ExtractionService(
        config.sources,
        config.limits,
        plugin.router,
        None,
        None,
        kinds=config.kinds,
        fetch_page=plugin.fetch_page,
    )
    plugin.process_share = AsyncMock()
    return plugin


def api_result(data, *, success=True):
    return {"success": True, "result": {"schema_version": 1, "success": success, "data": data}}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "text",
    [
        "https://news.example/story",
        "别点开，我只是存一下 https://news.example/story",
        "讨论" * 55 + " https://news.example/story",
        "https://download.example/package.zip",
        "https://storage.example/page?from=share",
        "https://one.example/page https://two.example/page",
    ],
)
async def test_web_links_never_take_over_chat_or_schedule_default_background_work(text):
    plugin = configured_hook(Config(bot={"enabled": True}, insights_enabled=True), call=AsyncMock())
    assert await plugin.passive_extract(inbound(text)) == {"action": "continue"}
    assert not plugin.jobs and not plugin.router.cooling("qq-stream")
    plugin.ctx.chat.open_session.assert_not_awaited()
    plugin.ctx.api.get.assert_not_awaited()
    plugin.process_share.assert_not_called()


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/a/b/releases/download/v1/archive.zip",
        "https://github.com/a/b/releases/latest/download/archive.zip",
        "https://github.com/a/b/releases/tag",
        "https://github.com/a/b/issues/new",
        "https://github.com/a/b/pull/3.patch",
        "https://github.com/a/b/pulls/3",
        "https://github.com/a/b/issues/3/not-a-page",
        "https://github.com/a/b/pull/3#issuecomment-wrong",
        "https://github.com/bad%20owner/project",
        "https://www.bilibili.com/video/download.zip",
        "https://www.bilibili.com/video/av2/extra",
        "https://www.bilibili.com/read/mobile",
        "https://x.com/example/status/42/download",
        "https://x.com/example/status/42/photo/wrong",
        "https://www.douyin.com/video/42.zip",
        "https://www.douyin.com/note/42?modal_id=wrong",
        "https://weibo.com/ttarticle/p/show?id=wrong",
        "https://mp.weixin.qq.com/s",
        "https://tieba.baidu.com/p/42.zip",
        "https://www.zhihu.com/question/42.zip",
        "https://bbs.nga.cn/read.php.zip",
        "https://www.douban.com/group/topic/42.zip",
    ],
)
async def test_unsupported_platform_path_never_claims_chat_or_falls_back_to_search(url):
    plugin = configured_hook(Config(bot={"enabled": True}, insights_enabled=True, insights_web_enabled=True))
    assert not plugin.service.matches(url)
    assert await plugin.passive_extract(inbound(url)) == {"action": "continue"}
    assert not (await plugin.api_extract(url, allow_search=True, group_id="123"))["success"]
    assert not plugin.jobs and not plugin.router.cooling("qq-stream")
    plugin.ctx.chat.open_session.assert_not_awaited()
    plugin.ctx.api.get.assert_not_awaited()
    plugin.process_share.assert_not_called()


async def test_download_link_does_not_consume_limit_before_valid_release():
    plugin = configured_hook(Config(bot={"enabled": True}, limits={"max_links": 1}))
    release = "https://github.com/a/b/releases/tag/SDK/v1"
    message = inbound("https://github.com/a/b/releases/download/v1/package.zip " + release)
    assert "modified_kwargs" in await plugin.passive_extract(message)
    await asyncio.gather(*plugin.jobs)
    targets, _, output, _ = plugin.process_share.await_args.args
    assert output and [target.url for target in targets] == [release]


@pytest.mark.parametrize(
    "invalid,valid",
    [
        ("https://x.com/test/status/42/download", "https://x.com/test/status/42"),
        ("https://github.com//owner/repo", "https://github.com/owner/repo"),
        ("https://www.douyin.com/video/42?modal_id=wrong", "https://www.douyin.com/video/42"),
    ],
)
async def test_invalid_share_cannot_hide_valid_link_with_same_content_key(invalid, valid):
    plugin = configured_hook(Config(bot={"enabled": True}, limits={"max_links": 1}))
    assert detect_links(invalid)[0].doc_id == detect_links(valid)[0].doc_id
    assert "modified_kwargs" in await plugin.passive_extract(inbound(f"{invalid} {valid} {valid}"))
    await asyncio.gather(*plugin.jobs)
    targets, _, output, _ = plugin.process_share.await_args.args
    assert output and [target.url for target in targets] == [valid]


@pytest.mark.parametrize("key", ["jumpUrl", "qqdocurl", "contentJumpUrl", "url"])
async def test_only_structured_card_url_gets_the_context_limit_exception(key):
    plugin = configured_hook(Config(bot={"enabled": True, "max_share_context_chars": 0}))
    card = "https://b23.tv/demo"
    message = inbound("长标题" * 50 + " https://github.com/another/project")
    message["message_info"]["additional_config"] = {
        "platform_card_payloads": [{"payload": {"meta": {"detail_1": {key: card}}}}]
    }
    assert "modified_kwargs" in await plugin.passive_extract(message)
    await asyncio.gather(*plugin.jobs)
    targets, _, output, _ = plugin.process_share.await_args.args
    assert output and [target.url for target in targets] == [card]


@pytest.mark.parametrize("processed", [True, False])
async def test_plain_link_label_obeys_context_limit_and_can_still_be_collected(processed):
    plugin = configured_hook(Config(bot={"enabled": True}, insights_enabled=True))
    url = "https://github.com/a/b"
    text = "字" * 101 + "，链接: " + url
    message = inbound(text if processed else "")
    message["raw_message"] = [{"type": "text", "data": text}]
    assert await plugin.passive_extract(message) == {"action": "continue"}
    await asyncio.gather(*plugin.jobs)
    targets, _, output, _ = plugin.process_share.await_args.args
    assert not output and [target.url for target in targets] == [url]
    assert not plugin.router.cooling("qq-stream")
    plugin.ctx.chat.open_session.assert_not_awaited()


async def test_raw_plain_link_can_trigger_but_a_label_does_not_bypass_share_only_mode():
    plugin = configured_hook(Config(bot={"enabled": True, "max_share_context_chars": 0}))
    url = "https://github.com/a/b"
    message = inbound("")
    message["raw_message"] = [{"type": "text", "data": "文件名，链接: " + url}]
    assert await plugin.passive_extract(message) == {"action": "continue"}
    plugin.process_share.assert_not_called()
    message["raw_message"][0]["data"] = url
    assert "modified_kwargs" in await plugin.passive_extract(message)
    await asyncio.gather(*plugin.jobs)
    plugin.process_share.assert_awaited_once()


@pytest.mark.parametrize("separator", [":", "："])
async def test_quoted_links_never_reenter_through_raw_text_without_reply_flag(separator):
    plugin = configured_hook(Config(bot={"enabled": True}, insights_enabled=True))
    text = f"[回复了甲的消息{separator} [图片] 链接: https://github.com/a/b] 谢谢"
    message = inbound(text)
    message["raw_message"] = [{"type": "text", "data": text}]
    assert await plugin.passive_extract(message) == {"action": "continue"}
    assert not plugin.jobs and not plugin.router.cooling("qq-stream")
    plugin.ctx.api.get.assert_not_awaited()
    plugin.process_share.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("web_enabled", [False, True])
async def test_native_cards_take_priority_even_when_web_collection_is_enabled(web_enabled):
    config = Config(
        bot={"enabled": True},
        insights_enabled=True,
        insights_web_enabled=web_enabled,
        limits={"max_links": 2},
    )
    plugin = configured_hook(config)
    decision = await plugin.passive_extract(
        inbound(
            "https://one.example/a https://two.example/b https://github.com/a/b https://x.com/test/status/20"
        )
    )
    await asyncio.gather(*plugin.jobs)
    assert decision["modified_kwargs"]["message"]["message_info"]["additional_config"]["service_handled"]
    targets, _, output, _ = plugin.process_share.await_args.args
    assert output and [target.platform for target in targets] == ["github", "x_twitter"]


@pytest.mark.asyncio
async def test_duplicate_native_and_web_collection_never_take_over_chat():
    config = Config(bot={"enabled": True}, insights_enabled=True, insights_web_enabled=True)
    plugin = configured_hook(config)
    plugin.router.record_sent("qq-stream", detect_links("https://github.com/a/b")[0].doc_id)
    decision = await plugin.passive_extract(inbound("https://github.com/a/b https://news.example/story"))
    await asyncio.gather(*plugin.jobs)
    assert decision == {"action": "continue"}
    targets, _, output, _ = plugin.process_share.await_args.args
    assert not output and [target.platform for target in targets] == ["generic"]
    assert not plugin.router.cooling("qq-stream")


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", [None, False, "true", 1, TimeoutError(), ConnectionError()])
async def test_collection_needs_explicit_consent_before_resolving_or_reading(answer):
    call = AsyncMock(return_value=api_result({"value": answer}))
    if isinstance(answer, Exception):
        call.side_effect = answer
    plugin = configured_hook(Config(insights_enabled=True, insights_web_enabled=True), call=call)
    del plugin.process_share
    plugin.service.resolve = AsyncMock()
    plugin.service.get = AsyncMock()
    decision = await plugin.passive_extract(inbound("https://b23.tv/demo https://news.example/story"))
    await asyncio.gather(*plugin.jobs)
    assert decision == {"action": "continue"}
    call.assert_awaited_once_with(
        "zeyr.mai-insights.can_ingest_shared_link", version="1", platform="qq", group_id="123", user_id="456"
    )
    plugin.service.resolve.assert_not_awaited()
    plugin.service.get.assert_not_awaited()
    assert not plugin.router.cooling("insights:qq-stream") and not plugin.router.cooling("qq-stream")


@pytest.mark.asyncio
async def test_observation_status_timeout_never_claims_conversation():
    plugin = configured_hook(Config(bot={"enabled": True}), call=AsyncMock(side_effect=TimeoutError()))
    assert await plugin.passive_extract(inbound("https://github.com/a/b")) == {"action": "continue"}
    plugin.ctx.chat.open_session.assert_not_awaited()
    plugin.process_share.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer",
    [
        api_result({"value": True}),
        api_result(None),
        api_result({}),
        api_result({"value": 0}),
        api_result({"value": "false"}),
        api_result({"value": False}, success=False),
        TimeoutError(),
    ],
)
async def test_registered_bot_or_uncertain_sender_preserves_conversation(answer):
    async def lookup(name, **kwargs):
        if name == "zeyr.mai-circle.is_bot":
            if isinstance(answer, Exception):
                raise answer
            return answer
        return api_result({"value": False})

    call = AsyncMock(side_effect=lookup)
    plugin = configured_hook(Config(bot={"enabled": True}), call=call)
    assert await plugin.passive_extract(inbound("https://github.com/a/b")) == {"action": "continue"}
    call.assert_any_await("zeyr.mai-circle.is_bot", version="1", platform="qq", user_id="456")
    plugin.ctx.chat.open_session.assert_not_awaited()
    plugin.process_share.assert_not_called()
    assert not plugin.router.cooling("qq-stream")


@pytest.mark.asyncio
async def test_card_checks_run_together_and_cancel_blocked_peers():
    started = set()
    cancelled = set()

    async def blocked(name, **kwargs):
        started.add(name)
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.add(name)

    plugin = configured_hook(Config(bot={"enabled": True}), call=blocked)
    async with asyncio.timeout(3):
        assert await plugin.passive_extract(inbound("https://github.com/a/b")) == {"action": "continue"}
    assert started == cancelled == {"zeyr.mai-insights.is_observation_group", "zeyr.mai-circle.is_bot"}
    plugin.ctx.chat.open_session.assert_not_awaited()
    plugin.process_share.assert_not_called()


@pytest.mark.asyncio
async def test_card_without_sender_only_checks_observation_group():
    call = AsyncMock(return_value=api_result({"value": False}))
    plugin = configured_hook(Config(bot={"enabled": True}), call=call)
    message = inbound("https://github.com/a/b")
    message["message_info"].pop("user_info")
    assert "modified_kwargs" in await plugin.passive_extract(message)
    await asyncio.gather(*plugin.jobs)
    call.assert_awaited_once_with(
        "zeyr.mai-insights.is_observation_group", version="1", platform="qq", group_id="123"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("flag", ["circle_is_bot", "service_handled"])
async def test_handled_or_bot_message_skips_all_share_work(flag):
    plugin = configured_hook(Config(bot={"enabled": True}, insights_enabled=True))
    message = inbound("https://github.com/owner/project")
    message["message_info"]["additional_config"] = {flag: True}
    assert await plugin.passive_extract(message) == {"action": "continue"}
    plugin.ctx.api.get.assert_not_awaited()
    plugin.ctx.chat.open_session.assert_not_awaited()
    plugin.process_share.assert_not_called()
    assert not plugin.router.cooling("qq-stream")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "flag", ["is_self", "is_bot", "is_notify", "is_command", "is_at", "is_mentioned", "reply_to"]
)
async def test_ignored_messages_do_not_schedule_cards_or_ingest_even_without_account_id(flag):
    plugin = configured_hook(Config(bot={"enabled": True}, insights_enabled=True))
    message = inbound("https://github.com/owner/project")
    message.pop("account_id")
    message[flag] = True
    assert await plugin.passive_extract(message) == {"action": "continue"}
    plugin.ctx.api.get.assert_not_awaited()
    plugin.process_share.assert_not_called()


@pytest.mark.asyncio
async def test_ingest_preflight_allows_time_for_nested_scope_and_bot_checks(monkeypatch):
    from deep_extract.bot import ShareIdentity

    peer = AsyncMock(return_value={"value": True})
    monkeypatch.setattr("deep_extract.bot.confirmed_api", peer)
    plugin = configured_hook(Config(insights_enabled=True))
    assert await plugin.can_ingest(ShareIdentity(platform="qq", user_id="u", group_id="g"))
    assert peer.await_args.kwargs["timeout_seconds"] > 0.4 + 1.2


@pytest.mark.asyncio
async def test_optional_api_accepts_sdk_normalized_host_response():
    async def rpc_call(method, plugin_id, payload):
        assert method == "cap.call"
        assert plugin_id == "zeyr.deep-extract"
        if payload["capability"] == "api.get":
            return {"success": True, "api": {"version": "1"}}
        assert payload["capability"] == "api.call"
        return api_result({"value": True})

    ctx = PluginContext("zeyr.deep-extract", rpc_call=rpc_call)
    assert await optional_api(ctx, "zeyr.mai-insights.is_observation_group") == {"value": True}


@pytest.mark.asyncio
async def test_silent_hook_reserves_exact_stream_and_preserves_conversation():
    strict_plugin = configured_hook(
        Config(bot={"enabled": True, "max_share_context_chars": 0}, limits={"cooldown_seconds": 0})
    )
    assert await strict_plugin.passive_extract(inbound("帮我解读 https://github.com/a/b")) == {
        "action": "continue"
    }
    assert (await strict_plugin.passive_extract(inbound("https://github.com/a/b")))["modified_kwargs"][
        "message"
    ]["message_info"]["additional_config"]["service_handled"] is True
    await strict_plugin.on_unload()
    strict_plugin.ctx.chat.open_session.assert_awaited_once_with(
        "qq", "group", group_id="123", account_id="bot", scope=""
    )

    plugin = configured_hook(
        Config(bot={"enabled": True, "max_share_context_chars": 100}, limits={"cooldown_seconds": 0})
    )
    long_msg = "字" * 105 + " https://github.com/a/b"
    assert await plugin.passive_extract(inbound(long_msg)) == {"action": "continue"}
    assert (await plugin.passive_extract(inbound("好家伙快看看这个项目 https://github.com/a/b")))[
        "modified_kwargs"
    ]["message"]["message_info"]["additional_config"]["service_handled"] is True
    await plugin.on_unload()


@pytest.mark.asyncio
@pytest.mark.parametrize("insights_enabled", [False, True])
async def test_observation_group_remains_silent(insights_enabled):
    call = AsyncMock(
        side_effect=lambda name, **kwargs: api_result({"value": name.endswith("is_observation_group")})
    )
    plugin = configured_hook(Config(bot={"enabled": True}, insights_enabled=insights_enabled), call=call)
    try:
        assert await plugin.passive_extract(inbound("https://github.com/a/b")) == {"action": "continue"}
        plugin.ctx.chat.open_session.assert_not_awaited()
        call.assert_any_await(
            "zeyr.mai-insights.is_observation_group", version="1", platform="qq", group_id="123"
        )
        if insights_enabled:
            await asyncio.gather(*plugin.jobs)
            assert plugin.process_share.await_args.args[2] is False
        else:
            plugin.process_share.assert_not_called()
    finally:
        await plugin.on_unload()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scope", [{"exclude": ["@set:quiet"]}, {"mode": "blacklist", "groups": ["@tag:quiet"]}]
)
@pytest.mark.parametrize(
    "groups,success,expected", [(["123"], True, False), (["999"], True, True), ([], False, False)]
)
async def test_scope_references_use_host_envelope(scope, groups, success, expected):
    call = AsyncMock(return_value=api_result({"resolved": True, "groups": groups}, success=success))
    plugin = configured_hook(Config(scope=scope), call=call)
    assert await plugin.in_scope(inbound("")) is expected


@pytest.mark.asyncio
async def test_failed_session_does_not_start_cooldown_and_later_share_continues():
    open_session = AsyncMock(side_effect=[TimeoutError, {"stream_id": "qq-stream"}])
    plugin = configured_hook(Config(bot={"enabled": True}), open_session=open_session)
    try:
        assert await plugin.passive_extract(inbound("https://github.com/a/b")) == {"action": "continue"}
        assert (await plugin.passive_extract(inbound("https://github.com/a/c")))["modified_kwargs"][
            "message"
        ]["message_info"]["additional_config"]["service_handled"] is True
        assert await plugin.passive_extract(inbound("https://github.com/a/d")) == {"action": "continue"}
        assert open_session.await_count == 2
        assert plugin.process_share.call_count == 1
    finally:
        await plugin.on_unload()


@pytest.mark.asyncio
async def test_hook_rechecks_cooldown_after_overlapping_session_opens():
    ready = asyncio.Event()

    async def open_session(*args, **kwargs):
        if session.await_count == 2:
            ready.set()
        await ready.wait()
        return {"stream_id": "qq-stream"}

    session = AsyncMock(side_effect=open_session)
    plugin = configured_hook(Config(bot={"enabled": True}), open_session=session)
    try:
        decisions = await asyncio.gather(
            plugin.passive_extract(inbound("https://github.com/a/b")),
            plugin.passive_extract(inbound("https://github.com/a/c")),
        )
        assert sum("modified_kwargs" in decision for decision in decisions) == 1
        assert plugin.process_share.call_count == 1
    finally:
        await plugin.on_unload()


@pytest.mark.asyncio
async def test_full_queue_and_known_duplicates_preserve_inbound_message():
    plugin = configured_hook(Config(bot={"enabled": True}, limits={"max_parallel": 1}))
    available = asyncio.Event()
    plugin.jobs.update(asyncio.create_task(available.wait()) for _ in range(2))
    message = inbound("https://github.com/a/b")
    try:
        assert await plugin.passive_extract(message) == {"action": "continue"}
        plugin.ctx.chat.open_session.assert_not_awaited()
        available.set()
        await asyncio.gather(*plugin.jobs)
        plugin.jobs.clear()
        plugin.router.duplicate("qq-stream", detect_links(message["processed_plain_text"])[0].doc_id)
        assert await plugin.passive_extract(message) == {"action": "continue"}
        plugin.ctx.chat.open_session.assert_not_awaited()
        assert not plugin.router.cooling("qq-stream")
        plugin.process_share.assert_not_called()
    finally:
        await plugin.on_unload()


@pytest.mark.asyncio
async def test_pending_link_after_cooldown_neither_claims_chat_nor_consumes_link_limit(monkeypatch):
    now = 10.0
    monkeypatch.setattr("deep_extract.router.time", SimpleNamespace(monotonic=lambda: now))
    plugin = configured_hook(Config(bot={"enabled": True}, limits={"max_links": 1}, insights_enabled=True))
    url = "https://github.com/owner/project"
    doc_id = detect_links(url)[0].doc_id
    assert plugin.router.claim("qq-stream", doc_id) == "claimed"
    plugin.router.record_session("qq-stream")
    now += plugin.router.cooldown_seconds + 1
    assert await plugin.passive_extract(inbound(url)) == {"action": "continue"}
    plugin.ctx.api.get.assert_not_awaited()
    plugin.ctx.chat.open_session.assert_not_awaited()
    plugin.process_share.assert_not_called()
    assert not plugin.router.cooling("qq-stream") and not plugin.router.seen("qq-stream", doc_id)
    assert plugin.router.claim_status("qq-stream", doc_id) == "pending"
    other = "https://github.com/owner/other"
    assert "modified_kwargs" in await plugin.passive_extract(inbound(f"{url} {other}"))
    await asyncio.gather(*plugin.jobs)
    targets, _, output, _ = plugin.process_share.await_args.args
    assert output and [target.doc_id for target in targets] == [detect_links(other)[0].doc_id]


@pytest.mark.asyncio
async def test_link_claimed_during_session_open_preserves_chat_and_releases_for_retry():
    message = inbound("https://github.com/owner/project")
    doc_id = detect_links(message["processed_plain_text"])[0].doc_id

    async def open_session(*args, **kwargs):
        plugin.router.claim("qq-stream", doc_id)
        return {"stream_id": "qq-stream"}

    plugin = configured_hook(Config(bot={"enabled": True}), open_session=AsyncMock(side_effect=open_session))
    assert await plugin.passive_extract(message) == {"action": "continue"}
    assert not plugin.router.cooling("qq-stream")
    plugin.process_share.assert_not_called()
    plugin.router.release("qq-stream", doc_id)
    plugin.ctx.chat.open_session = AsyncMock(return_value={"stream_id": "qq-stream"})
    assert "modified_kwargs" in await plugin.passive_extract(message)
    await asyncio.gather(*plugin.jobs)
    plugin.process_share.assert_awaited_once()


@pytest.mark.asyncio
async def test_render_unavailable_sends_historyless_fallback(monkeypatch):
    plugin = Plugin()
    plugin._plugin_config_instance = Config()
    hybrid = AsyncMock(return_value={"sent": True})
    plugin._ctx = SimpleNamespace(send=SimpleNamespace(hybrid=hybrid))
    monkeypatch.setattr("deep_extract.bot.render_cards", AsyncMock(return_value=[]))
    await plugin.send_doc(
        NormalizedDoc(
            "doc", "github", "https://github.com/a/b", "https://github.com/a/b", title="title", text="正文"
        ),
        "stream",
    )
    assert hybrid.call_args.args[0][0]["type"] == "text"
    assert hybrid.call_args.kwargs == {
        "service_output": True,
        "service_grant_id": "",
        "storage_message": False,
        "sync_to_maisaka_history": False,
        "return_details": True,
    }


def test_pagination_preserves_inline_image():
    illustration = CardBlock(image=b"image", height=900)
    pages, truncated = paginate([CardBlock(text="文" * 320), illustration], 3, budget=1000)
    assert not truncated
    assert pages[1] == [illustration]


@pytest.mark.parametrize("boundary", ["\n", "。", ". ", " ", ""])
def test_pagination_prefers_natural_breaks_and_preserves_text(boundary):
    first = "字" * 610 + boundary
    text = first + "longword" * 10
    pages, truncated = paginate([CardBlock(text=text)], 3, budget=820)
    assert not truncated
    assert len(pages) == 2
    assert "".join(block.text for page in pages for block in page) == text
    expected = first.rstrip() if boundary == ". " else first
    assert pages[0][0].text == (expected if boundary else text[:650])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "layout,direct,forwarded",
    [
        ("card_direct_attachments_forward", [b"one"], [b"two", b"three"]),
        ("all_direct", [b"one", b"two", b"three"], []),
        ("all_forward", [], [b"one", b"two", b"three"]),
    ],
)
async def test_bot_card_layout(monkeypatch, layout, direct, forwarded):
    plugin = Plugin()
    plugin._plugin_config_instance = Config(bot={"layout": layout})
    image = AsyncMock(return_value=True)
    forward = AsyncMock(return_value=True)
    plugin._ctx = SimpleNamespace(send=SimpleNamespace(image=image, forward=forward))
    monkeypatch.setattr("deep_extract.bot.render_cards", AsyncMock(return_value=[b"one", b"two", b"three"]))
    url = "https://github.com/a/b"
    await plugin.send_doc(NormalizedDoc("doc", "github", url, url, text="正文"), "stream")
    assert [base64.b64decode(call.args[0]) for call in image.await_args_list] == direct
    if forwarded:
        forward.assert_awaited_once()
        nodes = forward.await_args.args[0]
        assert [base64.b64decode(node["segments"][0]["content"]) for node in nodes] == forwarded
        assert forward.await_args.kwargs["storage_message"] is False
        assert forward.await_args.kwargs["sync_to_maisaka_history"] is False
    else:
        forward.assert_not_awaited()


@pytest.mark.asyncio
async def test_github_repository_card_keeps_description_and_skips_full_readme(monkeypatch):
    plugin = Plugin()
    plugin._plugin_config_instance = Config()
    plugin._ctx = SimpleNamespace(send=SimpleNamespace(image=AsyncMock(return_value=True)))
    render = AsyncMock(return_value=[b"summary card"])
    monkeypatch.setattr("deep_extract.bot.render_cards", render)
    monkeypatch.setattr(
        "deep_extract.bot.summarize_result", AsyncMock(return_value=("概括 README 内容", True))
    )
    url = "https://github.com/a/b"
    doc = NormalizedDoc("doc", "github", url, url, text="文" * 1100, metadata={"description": "仓库简介"})
    await plugin.send_doc(doc, "stream")
    render.assert_awaited_once()
    blocks = render.await_args.args[2]
    assert len(blocks) == 1
    assert blocks[0].kind == "summary"
    assert blocks[0].text == "概括 README 内容"


@pytest.mark.asyncio
async def test_render_uses_sdk_viewport_and_no_network(tmp_path):
    stream = io.BytesIO()
    Image.new("RGB", (100, 100)).save(stream, format="PNG")
    image = stream.getvalue()
    call = AsyncMock(return_value={"image_base64": base64.b64encode(image).decode()})
    ctx = SimpleNamespace(call_host_method=call, _normalize_capability_result=lambda name, value: value)
    plugin = SimpleNamespace(ctx=SimpleNamespace(render=RenderCapability(ctx)), cache=CacheStore(tmp_path))
    doc = NormalizedDoc("doc", "github", "https://github.com/a/b", "https://github.com/a/b", title="<script>")
    pages = await render_cards(plugin, doc, [CardBlock(text="<正文>")], "深读", 1)
    assert pages == [image]
    kwargs = call.await_args.kwargs["payload"]["args"]
    assert kwargs["viewport"] == {"width": 520, "height": 200}
    assert kwargs["full_page"] is True
    assert kwargs["allow_network"] is False
    assert "&lt;script&gt;" in kwargs["html"]


@pytest.mark.asyncio
async def test_bot_enabled_platforms_restricts_cards_only():
    cfg = Config(
        bot={"enabled": True, "enabled_platforms": ["bilibili"]},
        limits={"cooldown_seconds": 0},
        insights_enabled=True,
    )
    plugin = configured_hook(cfg)
    try:
        assert await plugin.passive_extract(inbound("https://github.com/a/b")) == {"action": "continue"}
        await asyncio.gather(*plugin.jobs)
        assert plugin.process_share.await_args.args[2] is False
        plugin.jobs.clear()
        assert (await plugin.passive_extract(inbound("https://www.bilibili.com/video/av2")))[
            "modified_kwargs"
        ]["message"]["message_info"]["additional_config"]["service_handled"] is True
        await asyncio.gather(*plugin.jobs)
        assert plugin.process_share.await_args.args[2] is True
    finally:
        await plugin.on_unload()


@pytest.mark.asyncio
async def test_bilibili_ai_summary_card_and_duration_badge(monkeypatch):
    plugin = Plugin()
    plugin._plugin_config_instance = Config()
    plugin._ctx = SimpleNamespace(send=SimpleNamespace(image=AsyncMock(return_value=True)))
    stream = io.BytesIO()
    Image.new("RGB", (320, 180), "#336699").save(stream, format="JPEG")
    plugin.media = SimpleNamespace(image=AsyncMock(return_value=(stream.getvalue(), (320, 180))))
    render = AsyncMock(return_value=[b"card"])
    monkeypatch.setattr("deep_extract.bot.render_cards", render)
    doc = NormalizedDoc(
        "doc_bili",
        "bilibili",
        "https://www.bilibili.com/video/BV1xx411c7mD",
        "https://www.bilibili.com/video/BV1xx411c7mD",
        title="B 站测试",
        author="UP主",
        text="AI 总结\n\n简介",
        media=[],
        metadata={
            "duration": 125,
            "description": "简介",
            "video_ai_summary": {
                "summary": "要点总览",
                "outline": [{"time": "01:05", "text": "章节一"}],
            },
        },
    )
    from deep_extract.models import MediaItem

    doc.media = [MediaItem("https://i0.hdslb.com/cover.jpg")]
    await plugin.send_doc(doc, "stream")
    blocks = render.await_args.args[2]
    assert blocks[0].kind == "image" and blocks[0].duration == "02:05"
    assert blocks[1].kind == "bili_ai" and blocks[1].title == "AI 视频总结"
    assert "[01:05] 章节一" in blocks[1].text


def test_platform_skins_themes_and_dynamic_split_tall():
    gh = NormalizedDoc(
        "g1",
        "github",
        "https://github.com/a/b/pull/1",
        "https://github.com/a/b/pull/1",
        title="PR Title",
        author="dev",
        metadata={"kind": "pr", "state": "merged", "language": "Python", "stars": 10},
    )
    gh_html = card(
        gh,
        [CardBlock(text="## Header\n\n```py\nprint('<xss>')\n```\n\n- **item**", kind="markdown")],
        1,
        2,
        "深读",
    )
    assert "pill-purple'" in gh_html and "Merged</span>" in gh_html
    assert "<h3>Header</h3>" in gh_html
    assert "&lt;xss&gt;" in gh_html and "<script>" not in gh_html
    cont_html = card(gh, [CardBlock(text="next")], 2, 2, "深读")
    assert "cont-head" in cont_html and "Merged</span>" not in cont_html

    nga_doc = NormalizedDoc(
        "n1",
        "nga",
        "https://bbs.nga.cn/read.php?tid=1",
        "https://bbs.nga.cn/read.php?tid=1",
        title="NGA",
        metadata={"forum_name": "议事厅", "floor": "5"},
    )
    nga_html = card(nga_doc, [CardBlock(text="正文")], 1, 1, "深读")
    assert "#fff8e6" in nga_html and "#5楼" in nga_html and "议事厅" in nga_html

    wb_doc = NormalizedDoc(
        "w1", "weibo", "https://m.weibo.cn/status/1", "https://m.weibo.cn/status/1", author="Alice"
    )
    wb_html = card(
        wb_doc,
        [
            CardBlock(text="主文"),
            CardBlock(text="被转发", kind="quote", title="转发 · Bob"),
            CardBlock(text="译文", kind="translation", title="简中译文"),
        ],
        1,
        1,
        "深读",
        theme="dark",
    )
    assert "#0d1117" in wb_html and "quote-card" in wb_html and "trans-section" in wb_html

    tall = Image.new("RGB", (600, 4500), "#161b22")
    raw = io.BytesIO()
    tall.save(raw, format="PNG")
    assert len(split_tall(raw.getvalue())) == 1
    tiles = split_tall(raw.getvalue(), max_height=4000)
    assert len(tiles) == 2
    with Image.open(io.BytesIO(tiles[0])) as first_tile:
        assert first_tile.getpixel((0, 0)) == (22, 27, 34)


@pytest.mark.asyncio
async def test_gallery_sends_capped_raw_images_while_article_keeps_inline_only(monkeypatch):
    from deep_extract.models import ContentBlock, MediaItem

    stream = io.BytesIO()
    Image.new("RGB", (200, 200), "#dd3344").save(stream, format="JPEG")
    img_bytes = stream.getvalue()

    plugin = Plugin()
    plugin._plugin_config_instance = Config(bot={"enabled": True, "max_send_images": 2})
    send_image = AsyncMock(return_value=True)
    plugin._ctx = SimpleNamespace(send=SimpleNamespace(image=send_image))
    plugin.media = SimpleNamespace(image=AsyncMock(return_value=(img_bytes, (200, 200))))
    render = AsyncMock(return_value=[b"long_card"])
    monkeypatch.setattr("deep_extract.bot.render_cards", render)

    xhs = NormalizedDoc(
        "x1",
        "xiaohongshu",
        "https://www.xiaohongshu.com/explore/1",
        "https://www.xiaohongshu.com/explore/1",
        title="小红书多图测试",
        author="博主",
        text="第一段笔记",
        media=[
            MediaItem("https://img.example.com/1.jpg"),
            MediaItem("https://img.example.com/2.jpg"),
            MediaItem("https://img.example.com/3.jpg"),
        ],
    )
    await plugin.send_doc(xhs, "stream")
    hero_block = render.await_args.args[2][0]
    assert hero_block.is_hero and hero_block.total_images == 3
    # 1 long card + 2 raw images (capped by max_send_images=2)
    assert send_image.await_count == 3

    send_image.reset_mock()
    render.reset_mock()
    wx = NormalizedDoc(
        "w2",
        "wechat",
        "https://mp.weixin.qq.com/s/abc",
        "https://mp.weixin.qq.com/s/abc",
        title="公众号长文",
        author="作者",
        text="正文内容",
        blocks=[
            ContentBlock(kind="text", text="第一段"),
            ContentBlock(kind="image", url="https://mmbiz.example.com/1.jpg"),
            ContentBlock(kind="image", url="https://mmbiz.example.com/2.jpg"),
        ],
        media=[
            MediaItem("https://mmbiz.example.com/1.jpg"),
            MediaItem("https://mmbiz.example.com/2.jpg"),
        ],
    )
    await plugin.send_doc(wx, "stream")
    # Article embeds images inline into the single long card and does NOT spam raw images
    assert send_image.await_count == 1


def test_all_platforms_have_svg_icons_and_clean_chinese_labels():
    from deep_extract.renderer.icons import PLATFORM_ICONS
    from deep_extract.renderer.templates import LABELS

    assert set(LABELS).issubset(set(PLATFORM_ICONS))
    schema = Plugin.build_config_schema()
    for sec_name, sec in schema["sections"].items():
        for field_name, meta in sec.get("fields", {}).items():
            label = str(meta.get("label") or "")
            assert label and label != field_name, (sec_name, field_name)
            if not meta.get("hidden"):
                assert len(label) <= 14, (sec_name, field_name, label)


@pytest.mark.asyncio
async def test_v2_extractors_avatars_and_archetype_routing():
    from deep_extract.extractors import bilibili, coolapk, wechat, x_twitter
    from deep_extract.network import Payload
    from deep_extract.renderer.icons import BILI_TV_BODY
    from deep_extract.renderer.templates import resolve_content_kind

    # 1. WeChat article vs 小绿书贴图号 (item_show_type == 8)
    wx_gal_target = detect_links("https://mp.weixin.qq.com/s/picnote")[0]
    wx_gal_html = (
        '<h1 id="activity-name">春日随拍</h1>'
        '<span id="js_name">摄影手记</span>'
        '<script>var round_head_img = "https://wx.qlogo.cn/head.jpg";'
        'var ct = "1700000000"; var item_show_type = "8";'
        "var picture_page_info_list = [{cdn_url: 'https://mmbiz.qpic.cn/1.jpg'}, "
        "{cdn_url: 'https://mmbiz.qpic.cn/2.jpg'}];</script>"
    ).encode()
    wx_net = AsyncMock()
    wx_net.fetch.return_value = Payload(wx_gal_target.url, wx_gal_html, "text/html")
    wx_doc = await wechat.extract(wx_gal_target, wx_net)
    assert resolve_content_kind(wx_doc) == "gallery"
    assert wx_doc.metadata["author_avatar"] == "https://wx.qlogo.cn/head.jpg"
    assert len(wx_doc.media) == 2
    assert wx_doc.published_at.startswith("2023-")

    # Strict no-fake-metrics rule on WeChat article
    wx_art_html = card(
        NormalizedDoc(
            "wa",
            "wechat",
            "https://mp.weixin.qq.com/s/art",
            "https://mp.weixin.qq.com/s/art",
            title="公众号文章",
            author="编辑部",
            text="纯净阅读",
            metadata={"content_kind": "article"},
        ),
        [CardBlock(text="纯净阅读")],
        1,
        1,
        "深读",
    )
    assert "<div class='hair-stats'>" not in wx_art_html
    assert "av-init" in wx_art_html

    # 2. Bilibili CV vs Opus dynamic
    cv_target = detect_links("https://www.bilibili.com/read/cv12345")[0]
    opus_target = detect_links("https://www.bilibili.com/opus/98765")[0]
    bili_html = (
        '<img class="up-face-image" src="//i0.hdslb.com/bfs/face/up.jpg">'
        '<span class="up-name">UP</span><div class="article-holder"><p>正文内容</p></div>'
    ).encode()
    bili_net = AsyncMock()
    bili_net.fetch.return_value = Payload(cv_target.url, bili_html, "text/html")
    cv_doc = await bilibili.extract(cv_target, bili_net)
    assert resolve_content_kind(cv_doc) == "article"
    assert cv_doc.metadata["author_avatar"] == "https://i0.hdslb.com/bfs/face/up.jpg"

    bili_net.fetch.return_value = Payload(opus_target.url, bili_html, "text/html")
    opus_doc = await bilibili.extract(opus_target, bili_net)
    assert resolve_content_kind(opus_doc) == "social_feed"

    # 3. Coolapk photo feed vs long article
    cool_target = detect_links("https://www.coolapk.com/feed/12345")[0]
    cool_net = AsyncMock()
    cool_net.fetch.return_value = Payload(
        cool_target.url,
        '<div class="feed-content"><p>短动态配图</p></div>'.encode(),
        "text/html",
    )
    cool_feed = await coolapk.extract(cool_target, cool_net, "coolapk", comments=0)
    assert resolve_content_kind(cool_feed) == "gallery"

    cool_net.fetch.return_value = Payload(
        cool_target.url,
        '<h1>长评测</h1><div class="article-content"><p>评测正文</p></div>'.encode(),
        "text/html",
    )
    cool_art = await coolapk.extract(cool_target, cool_net, "coolapk", comments=0)
    assert resolve_content_kind(cool_art) == "article"
    assert cool_art.metadata["social"] is False

    # 4. X handle + avatar + media_grid + Bilibili TV AI icon
    x_target = detect_links("https://x.com/karpathy/status/123456")[0]
    x_net = AsyncMock()
    x_net.fetch.return_value = Payload(
        x_target.url,
        b'{"tweet":{"text":"Hello","author":{"name":"Andrej","screen_name":"karpathy","avatar_url":"https://pbs.twimg.com/a.jpg"},"likes":99}}',
        "application/json",
    )
    x_doc = await x_twitter.extract(x_target, x_net, "fxtwitter")
    assert x_doc.metadata["author_handle"] == "karpathy"
    assert x_doc.metadata["author_avatar"] == "https://pbs.twimg.com/a.jpg"
    avatar_buf = io.BytesIO()
    Image.new("RGB", (64, 64), "#336699").save(avatar_buf, format="JPEG")
    x_html = card(x_doc, [CardBlock(text="Hello")], 1, 1, "深读", avatar=avatar_buf.getvalue())
    assert "@karpathy" in x_html and "data:image/jpeg;base64," in x_html

    bili_ai_html = card(
        NormalizedDoc("bv1", "bilibili", "https://www.bilibili.com/video/BV1xx411c7mD", "", title="视频"),
        [CardBlock(text="一句话总结\n\n[00:12] 核心段落", kind="bili_ai", title="AI 视频总结")],
        1,
        1,
        "深读",
    )
    assert BILI_TV_BODY in bili_ai_html
    assert "9.937 15.5" not in bili_ai_html  # no sparkles SVG in Bilibili AI summary
    assert "<html lang='zh-CN'>" in bili_ai_html

    # 5. Xiaohongshu crisp single wordmark + structured comments
    xhs_card = card(
        NormalizedDoc(
            "xhs2",
            "xiaohongshu",
            "https://www.xiaohongshu.com/explore/999",
            "https://www.xiaohongshu.com/explore/999",
            title="露营日记",
            author="阿木",
        ),
        [
            CardBlock(text="正文"),
            CardBlock(
                kind="comments",
                title="精选评论",
                comments=(
                    {
                        "author": "评论君",
                        "text": "这地方太好拍了",
                        "likes": 128,
                        "avatar_bytes": avatar_buf.getvalue(),
                        "created_at": "2026-12-01T14:20:00Z",
                        "badge": "UP主赞过",
                        "ip_location": "四川",
                    },
                ),
            ),
        ],
        1,
        1,
        "深读",
    )
    assert "<span class='xhs-wordmark'>小红书</span>" in xhs_card
    assert "UP主赞过" in xhs_card and "四川" in xhs_card and "128" in xhs_card

    # 6. Bilibili reply extractor populates commenter metadata
    bili_reply_net = AsyncMock()
    bili_reply_net.fetch.side_effect = [
        Payload(
            "https://api.bilibili.com/x/web-interface/view?aid=2",
            b'{"code":0,"data":{"bvid":"BV1xx411c7mD","cid":1,"title":"T","owner":{"name":"UP","mid":1,"face":"//i0.hdslb.com/up.jpg"},"stat":{"view":10}}}',
            "application/json",
        ),
        Payload(
            "https://api.bilibili.com/x/v2/reply",
            (
                '{"code":0,"data":{"hot":[{"member":{"uname":"路人甲","avatar":"http://i0.hdslb.com/a.jpg","level_info":{"current_level":6}},'
                '"content":{"message":"太棒了"},"like":42,"ctime":1700000000,'
                '"up_action":{"like":true},"reply_control":{"location":"IP属地：广东"}}]}}'
            ).encode(),
            "application/json",
        ),
    ]
    bv_doc = await bilibili.extract(
        detect_links("https://www.bilibili.com/video/av2")[0],
        bili_reply_net,
        comments=1,
        ai_summary=False,
        subtitle=False,
    )
    assert bv_doc.comments[0].avatar == "https://i0.hdslb.com/a.jpg"
    assert bv_doc.comments[0].badge == "UP主赞过"
    assert bv_doc.comments[0].ip_location == "广东"
    assert bv_doc.comments[0].likes == 42
    assert bv_doc.comments[0].created_at.startswith("2023-")

    # 7. share_message ignores debounce-merged GIF/emoji noise before links
    from deep_extract.bot import share_message

    merged_wx = {
        "processed_plain_text": "[表情包: ] [动图] GIF 200x200 · 62帧 · 1.9s 画面描述 https://mp.weixin.qq.com/s/abc"
    }
    _, only_wx = share_message(merged_wx)
    assert only_wx is True
    _, with_question = share_message({"processed_plain_text": "帮我看看 https://mp.weixin.qq.com/s/abc"})
    assert with_question is False

    # 8. Coolapk1s __NEXT_DATA__ parsing (gallery feed vs article feed)
    cool_next_html = (
        '<script id="__NEXT_DATA__" type="application/json">'
        '{"props":{"pageProps":{"feed":{"feedType":"feed","title":"竹本青的动态","message_title":"",'
        '"username":"竹本青","userAvatar":"http://avatar.coolapk.com/u.jpg","dateline":1700000000,'
        '"message":"第一段说明\\n<a class=\\"feed-link-tag\\">#今日热点#</a>",'
        '"picArr":["http://image.coolapk.com/1.jpg","http://image.coolapk.com/2.jpg"],'
        '"likenum":12,"replynum":3}}}}'
        "</script>"
    ).encode()
    cool_net.fetch.return_value = Payload(
        "https://www.coolapk1s.com/feed/75300004", cool_next_html, "text/html"
    )
    cool_next = await coolapk.extract(cool_target, cool_net, "coolapk1s", comments=0)
    assert resolve_content_kind(cool_next) == "gallery"
    assert cool_next.author == "竹本青"
    assert cool_next.metadata["author_avatar"] == "http://avatar.coolapk.com/u.jpg"
    assert len(cool_next.media) == 2
    assert cool_next.metadata["tags"] == ["今日热点"]

    # 9. Summary block renders inline markdown cleanly; X brand has no duplicate X text
    summary_html = card(
        x_doc,
        [CardBlock(text="核心提炼 **重要结论**。", kind="summary", title="AI 摘要")],
        1,
        1,
        "深读",
    )
    assert "<strong>重要结论</strong>" in summary_html and "**" not in summary_html
    assert "brand-x_twitter'>" in summary_html
    assert ">X</span>" not in summary_html
    assert "border-left:3px solid var(--accent)" not in summary_html

    # 10. GitHub top multi-language ratio bar while keeping single primary language in stats
    gh_bar_html = card(
        NormalizedDoc(
            "gh_bar",
            "github",
            "https://github.com/a/b",
            "https://github.com/a/b",
            title="a/b",
            author="a",
            metadata={
                "content_kind": "github",
                "kind": "repo",
                "language": "Python",
                "language_bars": [{"name": "Python", "pct": 78.5}, {"name": "TypeScript", "pct": 21.5}],
                "stars": 100,
            },
        ),
        [CardBlock(text="简介", kind="markdown")],
        1,
        1,
        "深读",
    )
    assert "class='gh-lang-bar'" in gh_bar_html
    assert "width:78.5%" in gh_bar_html and "78.5%" not in gh_bar_html.split("<div class='gh-stats'>")[1]

    # 11. PlatformToggles boolean switches drive sources.enabled_platforms
    cfg_toggled = Config(platforms={"zhihu": False, "tieba": False})
    assert "zhihu" not in cfg_toggled.sources.enabled_platforms
    assert "tieba" not in cfg_toggled.sources.enabled_platforms
    assert "bilibili" in cfg_toggled.sources.enabled_platforms


@pytest.mark.parametrize("separator", [":", "："])
def test_share_message_ignores_urls_inside_reply_quote(separator):
    from deep_extract.bot import share_message

    quoted_only, matched = share_message(
        {
            "processed_plain_text": f"[回复了张三的消息{separator} [图片] https://www.bilibili.com/video/BV1xx411c7mD] 哈哈确实"
        },
        max_context_chars=100,
    )
    assert "bilibili.com" not in quoted_only
    assert quoted_only == "哈哈确实"

    with_new_link, new_matched = share_message(
        {
            "processed_plain_text": f"[回复了张三的消息{separator} https://www.bilibili.com/video/BV1old] 看这个 https://github.com/a/b"
        },
        max_context_chars=100,
    )
    assert new_matched is True
    assert "BV1old" not in with_new_link
    assert "https://github.com/a/b" in with_new_link


def test_markdown_and_article_table_rendering():
    from bs4 import BeautifulSoup
    from deep_extract.extractors.base import blocks_for
    from deep_extract.renderer.templates import render_markdown

    md = (
        "#### 四级标题\n\n"
        "| 功能 | 状态 | 备注 |\n"
        "| :--- | :---: | ---: |\n"
        "| 表格 | **支持** | *对齐* |\n"
        "| 删去 | ~~旧版~~ | `v2` |\n\n"
        "1. 第一步\n"
        "2. 第二步\n\n"
        "- [x] 已完成\n"
        "- [ ] 待办\n\n"
        "> 第一行引用\n"
        "> 第二行引用\n\n"
        "---\n\n"
        "按 <kbd>Enter</kbd> 继续 ![截图](https://img.example/a.png)\n"
    )
    rendered = render_markdown(md)
    assert "<h5>四级标题</h5>" in rendered
    assert "<table class='md-table'>" in rendered
    assert "text-align:center" in rendered and "text-align:right" in rendered
    assert "<strong>支持</strong>" in rendered and "<em>对齐</em>" in rendered
    assert "<del>旧版</del>" in rendered
    assert "<ol><li>第一步</li><li>第二步</li></ol>" in rendered
    assert "md-chk checked" in rendered
    assert "<blockquote>第一行引用<br>第二行引用</blockquote>" in rendered
    assert "<hr class='md-hr'>" in rendered
    assert "<kbd>Enter</kbd>" in rendered
    assert "[图片: 截图]" in rendered and "![" not in rendered

    html_article = (
        "<div><h2>章节</h2><blockquote>名言</blockquote>"
        "<table><tr><th>列A</th><th>列B</th></tr><tr><td>值1</td><td>值2</td></tr></table>"
        "<p>普通段落</p></div>"
    )
    soup = BeautifulSoup(html_article, "html.parser")
    extracted, _ = blocks_for(soup.div, "https://example.com")
    kinds = [b.kind for b in extracted]
    assert kinds == ["markdown", "markdown", "markdown", "text"]
    assert "## 章节" in extracted[0].text
    assert "> 名言" in extracted[1].text
    assert "| 列A | 列B |" in extracted[2].text
    assert extracted[3].text == "普通段落"


@pytest.mark.asyncio
async def test_summary_failure_fallback_omits_fake_ai_summary_title(monkeypatch):
    plugin = Plugin()
    plugin._plugin_config_instance = Config()
    plugin._ctx = SimpleNamespace(send=SimpleNamespace(image=AsyncMock(return_value=True)))
    render = AsyncMock(return_value=[b"fallback card"])
    monkeypatch.setattr("deep_extract.bot.render_cards", render)
    monkeypatch.setattr(
        "deep_extract.bot.summarize_result", AsyncMock(return_value=("甲" * 1000 + "…", False))
    )
    url = "https://github.com/a/b"
    doc = NormalizedDoc("doc", "github", url, url, text="甲" * 1500, metadata={"kind": "repo"})
    await plugin.send_doc(doc, "stream")
    blocks = render.await_args.args[2]
    assert all(b.kind != "summary" for b in blocks)
    assert blocks[0].faded is True


@pytest.mark.asyncio
async def test_short_foreign_uses_ai_translation_without_truncation(monkeypatch):
    plugin = Plugin()
    plugin._plugin_config_instance = Config(bot={"translate": True})
    plugin._ctx = SimpleNamespace(send=SimpleNamespace(image=AsyncMock(return_value=True)))
    render = AsyncMock(return_value=[b"translated card"])
    monkeypatch.setattr("deep_extract.bot.render_cards", render)
    tr_mock = AsyncMock(return_value="这是完整译文")
    monkeypatch.setattr("deep_extract.bot.translate_text", tr_mock)
    english = " ".join(["hello"] * 120)
    doc = NormalizedDoc(
        "doc_en",
        "github",
        "https://github.com/a/b/issues/5",
        "https://github.com/a/b/issues/5",
        title="Short Issue",
        text=english,
        metadata={"kind": "issue", "number": "5", "state": "open"},
    )
    await plugin.send_doc(doc, "stream")
    tr_mock.assert_awaited_once()
    assert tr_mock.await_args.args[2] == english
    blocks = render.await_args.args[2]
    assert len(blocks) == 1
    assert blocks[0].kind == "translation"
    assert blocks[0].title == "AI 翻译"
    assert blocks[0].faded is False
    html = card(doc, blocks, 1, 1, "深读")
    assert "AI 翻译" in html
    assert "background:var(--soft)" not in html.split(".trans-section{")[1].split("}")[0]


@pytest.mark.asyncio
async def test_long_foreign_issue_runs_parallel_summary_and_pretruncated_translation(monkeypatch):
    from deep_extract.models import CommentItem
    from deep_extract.processors.language import effective_length

    plugin = Plugin()
    plugin._plugin_config_instance = Config(bot={"translate": True})
    plugin._ctx = SimpleNamespace(send=SimpleNamespace(image=AsyncMock(return_value=True)))
    render = AsyncMock(return_value=[b"issue card"])
    monkeypatch.setattr("deep_extract.bot.render_cards", render)
    sum_mock = AsyncMock(return_value=("简练问题摘要", True))
    tr_mock = AsyncMock(return_value="截断后的译文")
    monkeypatch.setattr("deep_extract.bot.summarize_result", sum_mock)
    monkeypatch.setattr("deep_extract.bot.translate_text", tr_mock)
    long_en = " ".join(["word"] * 1000)
    doc = NormalizedDoc(
        "doc_issue",
        "github",
        "https://github.com/a/b/issues/9",
        "https://github.com/a/b/issues/9",
        title="Long Issue",
        text=long_en,
        comments=[CommentItem("alice", "looks good", 2)],
        metadata={"kind": "issue", "number": "9", "state": "open"},
    )
    await plugin.send_doc(doc, "stream")
    sum_mock.assert_awaited_once()
    tr_mock.assert_awaited_once()
    sent_to_tr = tr_mock.await_args.args[2]
    assert effective_length(sent_to_tr) <= 1200
    assert len(sent_to_tr.split()) < 1000
    blocks = render.await_args.args[2]
    assert [b.kind for b in blocks] == ["summary", "translation", "comments"]
    assert blocks[1].faded is True and blocks[1].as_markdown is True


@pytest.mark.asyncio
async def test_github_code_file_card_highlighting_and_clamp(monkeypatch):
    plugin = Plugin()
    plugin._plugin_config_instance = Config(bot={"translate": True})
    plugin._ctx = SimpleNamespace(send=SimpleNamespace(image=AsyncMock(return_value=True)))
    render = AsyncMock(return_value=[b"code card"])
    monkeypatch.setattr("deep_extract.bot.render_cards", render)
    sum_mock = AsyncMock(return_value=("该模块负责核心路由分发。", True))
    tr_mock = AsyncMock()
    monkeypatch.setattr("deep_extract.bot.summarize_result", sum_mock)
    monkeypatch.setattr("deep_extract.bot.translate_text", tr_mock)

    code_lines = [f"def fn_{i}(x: int) -> int:\n    return x + {i}" for i in range(1, 25)]
    code_text = "\n".join(code_lines)
    doc = NormalizedDoc(
        "doc_code",
        "github",
        "https://github.com/a/b/blob/main/src/router.py#L4-L6",
        "https://github.com/a/b/blob/main/src/router.py#L4-L6",
        title="router.py",
        author="a",
        text=code_text,
        metadata={
            "kind": "file",
            "file_path": "src/router.py",
            "file_ref": "main",
            "file_lang": "python",
            "line_count": len(code_text.splitlines()),
            "line_start": 4,
            "line_end": 6,
        },
    )
    await plugin.send_doc(doc, "stream")
    tr_mock.assert_not_awaited()
    assert sum_mock.await_args.kwargs.get("force") is True
    blocks = render.await_args.args[2]
    assert [b.kind for b in blocks] == ["summary", "code"]
    assert blocks[1].faded is True
    assert blocks[1].highlight_lines == (4, 6)
    html = card(doc, blocks, 1, 1, "内容概要")
    assert "gh-file-bar" in html and "src/router.py" in html and "L4-L6" in html
    assert "is-clamped" in html and "code-fade" in html and "is-hl" in html
    assert "tok-" in html
