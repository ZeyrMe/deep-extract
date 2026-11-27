import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from deep_extract.cache_store import CacheStore
from deep_extract.config_models import Config
from deep_extract.detection import detect_links, weibo_mid
from deep_extract.ecosystem import ChatIdentity
from deep_extract.extractors import external, web_platforms, weibo
from deep_extract.network import Payload, SourceError, public_url
from deep_extract.plugin import Plugin
from deep_extract.processors.language import language
from deep_extract.service import ExtractionService, is_short


def test_weibo_bid_and_languages():
    desktop = "https://weibo.com/123/AbC12"
    mobile = f"https://m.weibo.cn/status/{weibo_mid(desktop)}"
    assert detect_links(desktop)[0].doc_id == detect_links(mobile)[0].doc_id
    assert weibo_mid("https://m.weibo.cn/status/123") == "123"
    assert language("これは日本語です") == "ja"
    assert language("한국어 테스트") == "ko"
    assert language("plain English text") == "foreign"


@pytest.mark.asyncio
async def test_weibo_mobile_article_uses_public_desktop_article():
    mobile = "https://card.weibo.com/article/m/show/id/2309405021671357546753"
    desktop = "https://weibo.com/ttarticle/p/show?id=2309405021671357546753"
    config = Config()
    payload = Payload(
        desktop,
        b'<div class="WB_artical"><div class="title">Title</div><span class="author1">Author</span>'
        b'<div class="WB_editor_iframe_new"><p>Article body</p><img src="https://example.org/pic.jpg">'
        b"</div></div>",
        "text/html",
    )
    network = SimpleNamespace(fetch=AsyncMock(return_value=payload))
    service = ExtractionService(config.sources, config.limits, None, network, None)
    target = service.matches(mobile)[0]
    assert target.doc_id == service.matches(desktop)[0].doc_id
    assert target.doc_id != service.matches(mobile + "#comment-42")[0].doc_id
    assert not service.matches("https://card.weibo.com/article/m/show/id/not-an-id")
    doc = await weibo.extract(target, network)
    assert network.fetch.await_args.args == ("weibo", desktop)
    assert doc.url == mobile
    assert (doc.title, doc.author, doc.text) == ("Title", "Author", "Article body")
    assert doc.media[0].url == "https://example.org/pic.jpg"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "short_url,destination",
    [
        ("https://bili2233.cn/av2", "https://www.bilibili.com/video/av2"),
        ("https://xhslink.cn/o/example", "https://www.xiaohongshu.com/explore/abc?xsec_token=fixture"),
    ],
)
async def test_verified_short_domains_resolve_to_same_platform(tmp_path, short_url, destination):
    config = Config()
    network = SimpleNamespace(fetch=AsyncMock(return_value=Payload(destination, b"", "")))
    service = ExtractionService(config.sources, config.limits, None, network, CacheStore(tmp_path))
    target = service.matches(short_url)[0]
    assert is_short(target)
    resolved = await service.resolve(target)
    assert resolved == service.matches(destination)[0]
    allowed = network.fetch.await_args.kwargs["allowed"]
    assert allowed("www.bilibili.com" if target.platform == "bilibili" else "www.xiaohongshu.com")
    assert not allowed("unrelated.example")


def test_token_is_preserved_in_fetch_target_but_redacted_publicly():
    target = detect_links("https://www.xiaohongshu.com/explore/a?xsec_token=keep&xsec_source=pc")[0]
    assert "xsec_token=keep" in target.url
    assert public_url(target.url) == "https://www.xiaohongshu.com/explore/a"


@pytest.mark.asyncio
async def test_xiaohongshu_state_preserves_upstream_token():
    target = detect_links("https://www.xiaohongshu.com/explore/abc?xsec_token=sample")[0]
    state = json.dumps({"note": {"noteId": "abc", "title": "A note", "desc": "Public content"}})
    network = SimpleNamespace(
        fetch=AsyncMock(
            return_value=Payload(
                target.url, f"<script>window.__INITIAL_STATE__={state};</script>".encode(), "text/html"
            )
        )
    )
    doc = await web_platforms.xiaohongshu(target, network)
    assert network.fetch.call_args.args[1].endswith("xsec_token=sample")
    assert doc.text == "Public content"
    assert "xsec_token" not in doc.url


@pytest.mark.asyncio
async def test_sidecar_rejects_mismatched_floor():
    target = detect_links("https://tieba.baidu.com/p/42#post-123")[0]
    response = Payload(
        "https://relay.example/",
        b'{"schema_version":1,"success":true,"data":{"text":"wrong floor"}}',
        "application/json",
    )
    network = SimpleNamespace(fetch=AsyncMock(return_value=response))
    with pytest.raises(SourceError, match="floor_unavailable"):
        await external.extract(target, network, "https://relay.example/", "")
    assert network.fetch.call_args.kwargs["payload"]["floor_target"] == "post-123"


@pytest.mark.asyncio
async def test_blacklist_and_user_scope_follow_ecosystem():
    plugin = Plugin()
    plugin._plugin_config_instance = Config(scope={"mode": "blacklist", "users": ["456"]})
    assert not await plugin.in_scope(ChatIdentity("qq", "123", "456"))
    assert await plugin.in_scope(ChatIdentity("qq", "123", "789"))
