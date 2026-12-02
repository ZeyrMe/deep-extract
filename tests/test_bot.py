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
    plugin.service = SimpleNamespace(matches=detect_links)
    plugin.router = RequestRouter(cooldown_seconds=config.limits.cooldown_seconds)
    plugin.process_share = AsyncMock()
    return plugin


def api_result(data, *, success=True):
    return {"success": True, "result": {"schema_version": 1, "success": success, "data": data}}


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
    plugin = configured_hook(Config(bot={"enabled": True}, limits={"cooldown_seconds": 0}))
    assert await plugin.passive_extract(inbound("帮我解读 https://github.com/a/b")) == {"action": "continue"}
    assert await plugin.passive_extract(inbound("https://github.com/a/b")) == {"action": "abort"}
    await plugin.on_unload()
    plugin.ctx.chat.open_session.assert_awaited_once_with(
        "qq", "group", group_id="123", account_id="bot", scope=""
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("insights_enabled", [False, True])
async def test_observation_group_remains_silent(insights_enabled):
    call = AsyncMock(return_value=api_result({"value": True}))
    plugin = configured_hook(Config(bot={"enabled": True}, insights_enabled=insights_enabled), call=call)
    try:
        assert await plugin.passive_extract(inbound("https://github.com/a/b")) == {"action": "continue"}
        plugin.ctx.chat.open_session.assert_not_awaited()
        call.assert_awaited_once_with(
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
        assert await plugin.passive_extract(inbound("https://github.com/a/c")) == {"action": "abort"}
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
        assert sorted(decision["action"] for decision in decisions) == ["abort", "continue"]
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
        plugin.ctx.chat.open_session.assert_awaited_once()
        assert not plugin.router.cooling("qq-stream")
        plugin.process_share.assert_not_called()
    finally:
        await plugin.on_unload()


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
    monkeypatch.setattr("deep_extract.bot.summarize", AsyncMock(return_value="概括 README 内容"))
    url = "https://github.com/a/b"
    doc = NormalizedDoc("doc", "github", url, url, text="文" * 1100, metadata={"description": "仓库简介"})
    await plugin.send_doc(doc, "stream")
    render.assert_awaited_once()
    assert render.await_args.args[2][0].text == "仓库简介\n\n概括 README 内容"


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
        assert await plugin.passive_extract(inbound("https://www.bilibili.com/video/av2")) == {
            "action": "abort"
        }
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
    assert blocks[1].kind == "callout" and blocks[1].title == "B 站 AI 视频要点"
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
    assert "pill-purple'>Merged" in gh_html
    assert "<h3>Header</h3>" in gh_html
    assert "&lt;xss&gt;" in gh_html and "<script>" not in gh_html
    cont_html = card(gh, [CardBlock(text="next")], 2, 2, "深读")
    assert "cont-head" in cont_html and ">Merged<" not in cont_html

    nga_doc = NormalizedDoc(
        "n1",
        "nga",
        "https://bbs.nga.cn/read.php?tid=1",
        "https://bbs.nga.cn/read.php?tid=1",
        title="NGA",
        metadata={"forum_name": "议事厅", "floor": "5"},
    )
    nga_html = card(nga_doc, [CardBlock(text="正文")], 1, 1, "深读")
    assert "#fff8e6" in nga_html and "议事厅 · #5" in nga_html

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
    assert "#0d1117" in wb_html and "quote-card" in wb_html and "translation-box" in wb_html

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
