import base64
import json
from unittest.mock import AsyncMock

import httpx
import pytest
from deep_extract.cache_store import CacheStore
from deep_extract.config_models import Config
from deep_extract.detection import detect_links
from deep_extract.extractors import github
from deep_extract.models import NormalizedDoc
from deep_extract.network import (
    API_USER_AGENT,
    BROWSER_USER_AGENT,
    Network,
    Payload,
    SourceError,
    public_address,
)
from deep_extract.plugin import Plugin
from deep_extract.router import RequestRouter
from maibot_sdk.config import extract_plugin_config_version
from maibot_sdk.config_widgets import ConfigWidgetSnapshot


@pytest.mark.asyncio
async def test_public_github_rejects_private_metadata():
    target = detect_links("https://github.com/owner/repo")[0]
    network = AsyncMock()
    network.fetch.return_value = Payload(target.url, b'{"private":true}', "application/json")
    with pytest.raises(SourceError, match="repository_not_public"):
        await github.extract(target, network)
    assert network.fetch.await_count == 1


@pytest.mark.asyncio
async def test_github_repository_keeps_description_and_readme_without_badges():
    target = detect_links("https://github.com/owner/repo")[0]
    network = AsyncMock()
    readme = (
        "<!-- internal\ncomment -->\n"
        "[![build](https://img.shields.io/badge/build-green)](https://example.org/build)\n"
        "![license](https://shields.io/badge/license-MIT)\n"
        "# Project\n\nPublic documentation.\n![diagram](docs/diagram.png)"
    )
    responses = [
        {"private": False, "description": "Project description"},
        {"content": base64.b64encode(readme.encode()).decode()},
        {"Python": 8000, "Shell": 2000},
    ]
    network.fetch.side_effect = [
        Payload(target.url, json.dumps(row).encode(), "application/json") for row in responses
    ]
    result = await github.extract(target, network)
    assert result.metadata["description"] == "Project description"
    assert result.metadata["language_bars"] == [
        {"name": "Python", "pct": 80.0},
        {"name": "Shell", "pct": 20.0},
    ]
    assert (
        result.text
        == "Project description\n\n# Project\n\nPublic documentation.\n![diagram](docs/diagram.png)"
    )


def test_plugin_decorators_load():
    assert Plugin.config_model is Config
    assert Plugin().service is None


def test_default_config_declares_runner_version():
    assert extract_plugin_config_version(Plugin.build_default_config()) == "0.1.0"


@pytest.mark.asyncio
@pytest.mark.parametrize("running", [False, True])
async def test_config_widgets_return_a_complete_snapshot(tmp_path, running):
    plugin = Plugin()
    plugin.set_plugin_config({})
    if running:
        plugin.service = object()
        plugin.cache = CacheStore(tmp_path)
    snapshot = ConfigWidgetSnapshot(
        widgets=plugin.config_widgets, states=await plugin.get_config_widget_state()
    )
    assert "尚未检查" in snapshot.states["ecosystem_status"].text
    assert snapshot.states["clear_cache"].disabled == (not running)
    assert snapshot.states["check_sources"].disabled == (not running)


@pytest.mark.asyncio
@pytest.mark.parametrize("platform,agent", [("github", API_USER_AGENT), ("wechat", BROWSER_USER_AGENT)])
async def test_network_pins_public_address_and_drops_auth_after_redirect(monkeypatch, platform, agent):
    requests = []

    async def resolve(host, port):
        return "93.184.216.34"

    def handler(request):
        requests.append(request)
        if request.headers["Host"] == "origin.example":
            return httpx.Response(302, headers={"location": "https://backup.example/item"})
        return httpx.Response(200, content=b"ok")

    network = Network(RequestRouter(interval_seconds=0))
    monkeypatch.setattr("deep_extract.network.public_address", resolve)
    monkeypatch.setattr(network, "client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    await network.fetch(platform, "https://origin.example/item", headers={"Authorization": "fixture"})
    assert requests[0].headers["Authorization"] == "fixture"
    assert "Authorization" not in requests[1].headers
    assert requests[1].url.host == "93.184.216.34"
    assert requests[1].extensions["sni_hostname"] == "backup.example"
    assert [request.headers["User-Agent"] for request in requests] == [agent, agent]


@pytest.mark.asyncio
async def test_public_address_denies_private_addresses():
    with pytest.raises(SourceError, match="address_denied"):
        await public_address("127.0.0.1", 443)


@pytest.mark.asyncio
async def test_tool_long_doc_is_paginated_and_searchable(tmp_path):
    plugin = Plugin()
    plugin._plugin_config_instance = Config(
        model={"summarize": False, "page_chars": 200, "llm_summary_threshold": 200}
    )
    plugin.cache = CacheStore(tmp_path)
    doc = NormalizedDoc(
        "doc_test",
        "github",
        "https://github.com/a/b",
        "https://github.com/a/b",
        text="甲" * 240 + "需要定位" + "乙" * 220,
    )
    plugin.cache.put_doc(doc)
    plugin.service = True
    plugin.load_doc = AsyncMock(return_value=doc)
    context = {"platform": "qq", "group_id": "123", "user_id": "456"}
    result = (await plugin.tool_extract(doc.url, **context))["data"]
    assert "text" not in result and result["page_count"] == 3
    assert result["summary"] == "甲" * 200 + "…"
    inspected = await plugin.tool_inspect(doc.doc_id, keyword="需要定位", **context)
    assert inspected["data"]["matches"][0]["page"] == 2
    assert not (await plugin.tool_inspect(doc.doc_id, page=4, **context))["success"]


def test_network_options_validates_proxy_url():
    with pytest.raises(ValueError, match="HTTP"):
        Config(network={"proxy_mode": "proxy_url", "proxy_url": "ftp://invalid"})
    cfg = Config(network={"proxy_mode": "proxy_url", "proxy_url": "http://127.0.0.1:7890"})
    assert cfg.network.proxy_mode == "proxy_url"


@pytest.mark.asyncio
async def test_network_fetch_routes_via_proxy_and_blocks_private_host(monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, content=b"proxied-ok")

    network = Network(
        RequestRouter(interval_seconds=0),
        proxy_mode="proxy_url",
        proxy_url="http://127.0.0.1:7890",
    )
    monkeypatch.setattr(
        network, "_proxy_client", lambda proxy: httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    payload = await network.fetch("x_twitter", "https://api.fxtwitter.com/jack/status/20")
    assert payload.body == b"proxied-ok"
    assert requests[0].url.host == "api.fxtwitter.com"
    with pytest.raises(SourceError, match="address_denied"):
        await network.fetch("x_twitter", "https://localhost/status/1")


@pytest.mark.asyncio
async def test_tool_and_api_return_friendly_chinese_errors():
    plugin = Plugin()
    plugin.set_plugin_config({})
    disabled = await plugin.tool_extract("https://github.com/a/b", platform="qq", group_id="1", user_id="2")
    assert not disabled["success"]
    assert "停用" in disabled["error"]
    plugin.service = type("S", (), {"matches": lambda self, v: []})()
    unsupported = await plugin.api_extract("https://example.com/unknown")
    assert not unsupported["success"]
    assert "暂不支持" in unsupported["error"]
