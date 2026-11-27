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
from deep_extract.renderer.render import render_cards
from deep_extract.router import RequestRouter
from maibot_sdk.capabilities.render import RenderCapability
from PIL import Image


def inbound(text):
    return dict(
        platform="qq",
        session_id="qq-stream",
        account_id="bot",
        processed_plain_text=text,
        message_info={"group_info": {"group_id": "123"}, "user_info": {"user_id": "456"}},
    )


@pytest.mark.asyncio
async def test_silent_hook_reserves_exact_stream_and_preserves_conversation():
    plugin = Plugin()
    plugin._plugin_config_instance = Config(bot={"enabled": True}, limits={"cooldown_seconds": 0})
    plugin._ctx = SimpleNamespace(
        api=SimpleNamespace(get=AsyncMock(return_value=None)),
        chat=SimpleNamespace(open_session=AsyncMock(return_value={"stream_id": "qq-stream"})),
    )
    plugin.service = SimpleNamespace(matches=detect_links)
    plugin.router = RequestRouter(cooldown_seconds=0)
    plugin.process_share = AsyncMock()
    assert await plugin.passive_extract(inbound("帮我解读 https://github.com/a/b")) == {"action": "continue"}
    assert await plugin.passive_extract(inbound("https://github.com/a/b")) == {"action": "abort"}
    await plugin.on_unload()
    plugin.ctx.chat.open_session.assert_awaited_once_with(
        "qq", "group", group_id="123", account_id="bot", scope=""
    )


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
        "storage_message": False,
        "sync_to_maisaka_history": False,
        "return_details": True,
    }


def test_pagination_preserves_inline_image():
    illustration = CardBlock(image=b"image", height=900)
    pages, truncated = paginate([CardBlock(text="文" * 320), illustration], 3, budget=1000)
    assert not truncated
    assert pages[1] == [illustration]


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
    assert kwargs["viewport"] == {"width": 760, "height": 1400}
    assert kwargs["allow_network"] is False
    assert "&lt;script&gt;" in kwargs["html"]
