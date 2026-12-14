import asyncio
import time
from enum import Enum
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from deep_extract.bot import INGEST_BATCH, INGEST_CAPACITY, INGEST_MAX_RETRIES, ShareIdentity
from deep_extract.config_models import Config
from deep_extract.detection import detect_links
from deep_extract.extractors import bilibili
from deep_extract.extractors.base import document
from deep_extract.network import Payload, SourceError
from deep_extract.plugin import Plugin
from deep_extract.router import RequestRouter
from deep_extract.runtime import StateFile, result
from maibot_sdk.context import PluginContext


@pytest.fixture
def plugin(tmp_path):
    instance = Plugin()
    instance._plugin_config_instance = Config(insights_enabled=True)
    instance._ctx = SimpleNamespace(
        logger=Mock(),
        api=SimpleNamespace(get=AsyncMock(return_value=True), call=AsyncMock(return_value=result({}))),
        paths=SimpleNamespace(data_dir=tmp_path, runtime_dir=tmp_path),
    )
    instance.ingest_outbox = StateFile(tmp_path / "ingest-outbox.json", {"schema_version": 1, "pending": {}})
    return instance


async def ingest(plugin):
    doc = document(detect_links("https://github.com/sample/repo")[0], title="公开项目")
    await plugin.ingest_shared(doc, ShareIdentity(platform="qq", group_id="1", user_id="2"), None)


def pending_row(attempts=0, retry_at=0):
    return {"payload": {"title": "公开项目"}, "attempts": attempts, "retry_at": retry_at}


@pytest.mark.parametrize("response", [result(error="群分享采集已关闭"), result({"skipped": "known_bot"})])
async def test_decided_ingest_does_not_queue_or_retain_pending(plugin, response):
    plugin.ctx.api.call.return_value = {"success": True, "result": response}
    await ingest(plugin)
    pending = plugin.ingest_outbox.data["pending"]
    assert pending == {}
    pending["legacy"] = pending_row()
    await plugin.flush_ingest_outbox()
    assert pending == {}
    assert StateFile(plugin.ingest_outbox.path, {"schema_version": 1}).data["pending"] == {}


async def test_missing_peer_preserves_previous_queue_during_parallel_startup(plugin):
    plugin.ctx.api.get.return_value = None
    await ingest(plugin)
    assert not plugin.ingest_outbox.data["pending"]
    plugin.ctx.api.get.side_effect = ConnectionError()
    await ingest(plugin)
    plugin.ctx.api.get.side_effect = None
    await ingest(plugin)
    pending = plugin.ingest_outbox.data["pending"]
    assert len(pending) == 1
    entry = next(iter(pending.values()))
    entry["retry_at"] = 0
    pending["spent"] = pending_row(attempts=INGEST_MAX_RETRIES - 1)
    await plugin.ingest_outbox.commit()
    plugin.ingest_outbox = StateFile(plugin.ingest_outbox.path, {"schema_version": 1})
    await plugin.flush_ingest_outbox()
    plugin.ctx.api.call.assert_not_awaited()
    plugin.ingest_outbox = StateFile(plugin.ingest_outbox.path, {"schema_version": 1})
    pending = plugin.ingest_outbox.data["pending"]
    assert len(pending) == 1 and "spent" not in pending
    queued = next(iter(pending.values()))
    assert queued["attempts"] == 1 and queued["retry_at"] > time.time()
    assert queued["expires_at"] == entry["expires_at"]
    queued["retry_at"] = 0
    plugin.ctx.api.get.return_value = True
    await plugin.flush_ingest_outbox()
    assert not pending
    plugin.ctx.api.call.assert_awaited_once()


@pytest.mark.parametrize(
    "code,retry",
    [("E_UNKNOWN", True), ("E_TIMEOUT", True), ("E_BACK_PRESSURE", True), ("E_CAPABILITY_DENIED", False)],
)
async def test_runner_rpc_errors_use_host_error_code(plugin, code, retry):
    class RPCError(Exception):
        pass

    error = RPCError()
    error.code = Enum("ErrorCode", {code: code}, type=str)(code)
    bridge = AsyncMock(side_effect=[{"success": True, "api": {"name": "ingest_shared_link"}}, error])
    plugin._set_context(PluginContext("zeyr.deep-extract", rpc_call=bridge))
    await ingest(plugin)
    assert bool(plugin.ingest_outbox.data["pending"]) is retry


async def test_ingest_queues_transport_failures_and_prioritizes_due_rows(plugin):
    plugin.ctx.api.call.return_value = {"success": False, "result": None}
    await ingest(plugin)
    pending = plugin.ingest_outbox.data["pending"]
    pending.update({str(index): pending_row(retry_at=time.time() + 60) for index in range(INGEST_BATCH)})
    pending["spent"] = pending_row(attempts=INGEST_MAX_RETRIES)
    pending["expired"] = dict(pending_row(), expires_at=0)
    pending["last"] = pending_row(attempts=INGEST_MAX_RETRIES - 1)
    pending["new"] = pending_row()
    plugin.ctx.api.call.side_effect = [TimeoutError(), result({"item_id": "accepted"})]
    await plugin.flush_ingest_outbox()
    assert len(pending) == INGEST_BATCH + 1
    assert not {"spent", "expired", "last", "new"}.intersection(pending)
    assert plugin.ctx.api.call.await_count == 3


async def test_ingest_caps_existing_queue_and_backs_off_without_blocking_newer_rows(plugin):
    pending = plugin.ingest_outbox.data["pending"]
    pending.update({str(index): pending_row() for index in range(INGEST_CAPACITY)})
    plugin.ctx.api.call.side_effect = TimeoutError()
    await ingest(plugin)
    assert len(pending) == INGEST_CAPACITY and "0" not in pending
    await plugin.flush_ingest_outbox()
    assert plugin.ctx.api.call.await_count == 1 + INGEST_BATCH
    assert pending["1"]["attempts"] == 1 and pending["1"]["retry_at"] > time.time()
    assert next(iter(pending)) == str(INGEST_BATCH + 1)
    plugin.config.insights_enabled = False
    await plugin.flush_ingest_outbox()
    assert not pending


async def test_ingest_propagates_cancellation(plugin):
    plugin.ctx.api.call.side_effect = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        await ingest(plugin)
    assert not plugin.ingest_outbox.data["pending"]


async def test_invalid_ingest_row_cannot_cancel_maintenance_for_remaining_rows(plugin):
    pending = plugin.ingest_outbox.data["pending"]
    pending.update(bad=pending_row(), good=pending_row())
    plugin.ctx.api.call.side_effect = [ValueError("bad payload"), result({"item_id": "ok"})]
    await plugin.flush_ingest_outbox()
    assert not pending
    assert plugin.ctx.api.call.await_count == 2
    plugin.ctx.logger.warning.assert_called_once()


async def test_unrecognized_web_page_uses_better_search_and_preserves_pagination(plugin):
    await plugin.on_load()
    try:
        plugin.ctx.api.call.side_effect = [
            result({"title": "文章", "text": "上篇", "next_offset": 2}),
            result({"text": "下篇", "next_offset": None}),
        ]
        url = "https://docs.example/item?token=private&chapter=1"
        response = await plugin.api_extract(url)
        assert response["data"]["text"] == "上篇下篇"
        assert response["data"]["metadata"]["source"] == "better-search"
        assert plugin.cache.get_doc(response["data"]["doc_id"]).title == "文章"
        plugin.ctx.api.call.assert_awaited_with(
            "zeyr.better-search.fetch", version="1", url="https://docs.example/item?chapter=1", offset=2
        )
        assert not (await plugin.api_extract(url, allow_search=False))["success"]
        assert not (await plugin.api_extract("https://github.com/"))["success"]
        assert plugin.ctx.api.call.await_count == 2
    finally:
        await plugin.on_unload()


async def test_uninstalled_search_does_not_take_over_group_chat(plugin):
    plugin.ctx.api.get.return_value = False
    plugin.config.bot.enabled = True
    await plugin.on_load()
    try:
        message = {
            "platform": "qq",
            "group_id": "group",
            "user_id": "sender",
            "stream_id": "session",
            "processed_plain_text": "https://docs.example/item",
        }
        assert await plugin.passive_extract(message) == {"action": "continue"}
        assert not plugin.jobs
        assert not (await plugin.api_extract(message["processed_plain_text"]))["success"]
        plugin.ctx.api.call.assert_not_awaited()
    finally:
        await plugin.on_unload()


async def test_bilibili_content_refusals_dont_trip_circuit_and_network_errors_do(plugin):
    target = detect_links("https://www.bilibili.com/video/av2")[0]
    plugin.router = RequestRouter()
    plugin.service = object()
    network = SimpleNamespace(fetch=AsyncMock())
    for code in (-404, 62002, 62004, 62012, -403):
        network.fetch.return_value = Payload(target.url, f'{{"code":{code}}}'.encode(), "application/json")
        with pytest.raises(SourceError, match="content_"):
            await plugin.router.run("bilibili:official", lambda: bilibili.extract(target, network))
    assert (await plugin.api_panel_snapshot())["data"]["circuits"] == []
    for _ in range(3):
        with pytest.raises(OSError):
            await plugin.router.run(
                "github:https://api.example/path?token=private", AsyncMock(side_effect=OSError())
            )
    circuit = (await plugin.api_panel_snapshot())["data"]["circuits"][0]
    assert circuit["source"] == "github:api.example"
    assert circuit["failures"] == 3
    assert 0 < circuit["remaining_seconds"] <= 600
