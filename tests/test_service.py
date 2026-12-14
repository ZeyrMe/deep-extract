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
from deep_extract.service import supported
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


@pytest.mark.parametrize(
    "route",
    ["releases/download/v1/tool.zip", "releases/latest/download/tool.zip", "issues/new", "releases/tag"],
)
async def test_github_rejects_unsupported_routes_before_fetching_repository(route):
    target = detect_links("https://github.com/owner/repo/" + route)[0]
    network = AsyncMock()
    with pytest.raises(SourceError, match="unsupported_github_path"):
        await github.extract(target, network)
    network.fetch.assert_not_awaited()


@pytest.mark.parametrize(
    "route,endpoint,kind",
    [
        ("issues", "issues?per_page=8", "list"),
        ("pull", "pulls?per_page=8", "list"),
        ("pulls", "pulls?per_page=8", "list"),
        ("releases", "releases?per_page=8", "list"),
        ("issues/42", "issues/42", "issue"),
        ("pull/42/files", "pulls/42", "pr"),
        ("pull/42/commits/abcdef", "pulls/42", "pr"),
        ("releases/latest", "releases/latest", "release"),
        ("releases/tag/SDK/v1", "releases/tags/SDK%2Fv1", "release"),
        ("tree/Main/README.md", "readme?ref=Main", "repo"),
    ],
)
async def test_github_supported_routes_use_matching_api_endpoint(route, endpoint, kind):
    target = detect_links("https://github.com/owner/repo/" + route)[0]
    assert supported(target, Config().kinds)
    network = AsyncMock()
    network.fetch.side_effect = [
        Payload(target.url, b'{"private":false}', "application/json"),
        Payload(target.url, b"[]" if kind == "list" else b"{}", "application/json"),
    ]
    doc = await github.extract(target, network)
    assert doc.metadata["kind"] == kind
    assert network.fetch.await_args.args[1] == "https://api.github.com/repos/owner/repo/" + endpoint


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

    network = Network(RequestRouter(interval_seconds=0), proxy_mode="direct")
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
    monkeypatch.setattr(
        "deep_extract.public_network.socket.getaddrinfo",
        lambda *args, **kwargs: [(None, None, None, None, ("93.184.216.34", 443))],
    )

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
    assert requests[0].url.host == "93.184.216.34"
    assert requests[0].headers["Host"] == "api.fxtwitter.com"
    tunnel = {}
    await requests[0].extensions["trace"]("proxy.start_tls.started", tunnel)
    assert tunnel["server_hostname"] == "api.fxtwitter.com"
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


def test_effective_length_and_latin_07_truncation():
    from deep_extract.processors.language import effective_length, truncate_to_units

    assert effective_length("中" * 1000) == 1000
    assert effective_length(" ".join(["word"] * 700)) == 1000
    assert effective_length(" ".join(["word"] * 701)) > 1000
    clipped, truncated = truncate_to_units(" ".join(["word"] * 1000), 1200)
    assert truncated is True
    assert effective_length(clipped) <= 1200
    assert len(clipped.split()) <= 840


def test_clean_readme_strips_html_badges_and_keeps_diagrams():
    raw = (
        "<div align='center'>\n"
        "<a href='https://x'><img src='https://img.shields.io/badge/a-b'></a>\n"
        "<picture><img src='https://api.star-history.com/chart?repos=a/b'></picture>\n"
        "# Title\n"
        "</div>\n\n"
        "![diagram](docs/diagram.png)\n"
    )
    cleaned = github.clean_readme(raw)
    assert "shields.io" not in cleaned
    assert "star-history" not in cleaned
    assert "# Title" in cleaned
    assert "![diagram](docs/diagram.png)" in cleaned


@pytest.mark.asyncio
async def test_github_code_file_and_repo_context_cache(tmp_path):
    cache = CacheStore(tmp_path)
    code_target = detect_links("https://github.com/owner/repo/blob/main/src/app.py#L2-L3")[0]
    code_src = "import os\n\ndef main():\n    return 1\n"
    readme_src = "# Repo\nThis project does awesome things."
    net = AsyncMock()
    net.fetch.side_effect = [
        Payload(
            code_target.url,
            json.dumps({"private": False, "description": "Repo desc"}).encode(),
            "application/json",
        ),
        Payload(
            code_target.url,
            json.dumps(
                {
                    "type": "file",
                    "size": len(code_src),
                    "encoding": "base64",
                    "content": base64.b64encode(code_src.encode()).decode(),
                }
            ).encode(),
            "application/json",
        ),
        Payload(
            code_target.url,
            json.dumps({"content": base64.b64encode(readme_src.encode()).decode()}).encode(),
            "application/json",
        ),
    ]
    doc = await github.extract(code_target, net, cache=cache)
    assert doc.metadata["kind"] == "file"
    assert doc.metadata["file_path"] == "src/app.py"
    assert doc.metadata["file_lang"] == "python"
    assert doc.metadata["line_start"] == 2 and doc.metadata["line_end"] == 3
    assert "awesome things" in doc.metadata["repo_readme_excerpt"]

    # When repo summary is cached, subpages reuse it without fetching README again.
    github.write_repo_cache(cache, "owner", "repo", "summary", "已缓存仓库摘要")
    pr_target = detect_links("https://github.com/owner/repo/pull/7")[0]
    pr_net = AsyncMock()
    pr_net.fetch.side_effect = [
        Payload(
            pr_target.url,
            json.dumps({"private": False, "description": "Repo desc"}).encode(),
            "application/json",
        ),
        Payload(
            pr_target.url,
            json.dumps(
                {
                    "title": "Fix bug",
                    "merged": False,
                    "state": "open",
                    "body": "fix",
                    "additions": 12,
                    "deletions": 4,
                    "changed_files": 2,
                }
            ).encode(),
            "application/json",
        ),
    ]
    pr_doc = await github.extract(pr_target, pr_net, comments=0, cache=cache)
    assert pr_net.fetch.await_count == 2
    assert pr_doc.metadata["additions"] == 12 and pr_doc.metadata["changed_files"] == 2

    # Binary files are rejected cleanly.
    bin_target = detect_links("https://github.com/owner/repo/blob/main/a.bin")[0]
    bin_net = AsyncMock()
    bin_net.fetch.side_effect = [
        Payload(bin_target.url, json.dumps({"private": False}).encode(), "application/json"),
        Payload(
            bin_target.url,
            json.dumps(
                {
                    "type": "file",
                    "size": 8,
                    "encoding": "base64",
                    "content": base64.b64encode(b"\x00\x01\x02\x03").decode(),
                }
            ).encode(),
            "application/json",
        ),
    ]
    with pytest.raises(SourceError, match="binary_file"):
        await github.extract(bin_target, bin_net)


@pytest.mark.asyncio
async def test_summarizer_uses_4096_tokens_and_injects_repo_context(tmp_path):
    from types import SimpleNamespace

    from deep_extract.processors.summarizer import SUMMARY_MAX_TOKENS, summarize_result

    cache = CacheStore(tmp_path)
    llm_calls = []

    async def fake_generate(messages, **kwargs):
        llm_calls.append((messages, kwargs))
        return {"response": "这是一个用于测试的项目摘要。"}

    plugin = SimpleNamespace(
        config=Config(),
        cache=cache,
        ctx=SimpleNamespace(llm=SimpleNamespace(generate=fake_generate)),
    )
    repo_doc = NormalizedDoc(
        "repo_doc",
        "github",
        "https://github.com/owner/repo",
        "https://github.com/owner/repo",
        title="owner/repo",
        text="word " * 800,
        metadata={"kind": "repo", "repo_slug": "owner/repo"},
    )
    summary_text, is_ai = await summarize_result(plugin, repo_doc, 1000, translate=True)
    assert is_ai is True
    assert "测试的项目摘要" in summary_text
    assert llm_calls[0][1]["max_tokens"] == SUMMARY_MAX_TOKENS == 4096
    assert llm_calls[0][1]["rpc_timeout_ms"] == 45000
    assert github.read_repo_cache(cache, "owner", "repo", "summary") == summary_text

    pr_doc = NormalizedDoc(
        "pr_doc",
        "github",
        "https://github.com/owner/repo/pull/8",
        "https://github.com/owner/repo/pull/8",
        title="Add caching",
        text="word " * 800,
        metadata={
            "kind": "pr",
            "repo_slug": "owner/repo",
            "number": "8",
            "state": "open",
            "additions": 10,
            "deletions": 2,
            "changed_files": 1,
        },
    )
    await summarize_result(plugin, pr_doc, 1000, translate=True)
    pr_payload = llm_calls[1][0][1]["content"]
    assert "仓库简介摘要：这是一个用于测试的项目摘要。" in pr_payload
    assert "[本次总结目标：Pull Request #8]" in pr_payload
    assert "+10/-2, 1 files" in pr_payload
