from unittest.mock import AsyncMock

import httpx
import pytest
from deep_extract.config_models import Config
from deep_extract.detection import detect_links
from deep_extract.extractors import github
from deep_extract.network import Network, Payload, SourceError, public_address
from deep_extract.plugin import Plugin
from deep_extract.router import RequestRouter


@pytest.mark.asyncio
async def test_public_github_rejects_private_metadata():
    target = detect_links("https://github.com/owner/repo")[0]
    network = AsyncMock()
    network.fetch.return_value = Payload(target.url, b'{"private":true}', "application/json")
    with pytest.raises(SourceError, match="repository_not_public"):
        await github.extract(target, network)
    assert network.fetch.await_count == 1


def test_plugin_decorators_load():
    assert Plugin.config_model is Config
    assert Plugin().service is None


@pytest.mark.asyncio
async def test_network_pins_public_address_and_drops_auth_after_redirect(monkeypatch):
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
    await network.fetch("probe", "https://origin.example/item", headers={"Authorization": "fixture"})
    assert requests[0].headers["Authorization"] == "fixture"
    assert "Authorization" not in requests[1].headers
    assert requests[1].url.host == "93.184.216.34"
    assert requests[1].extensions["sni_hostname"] == "backup.example"


@pytest.mark.asyncio
async def test_public_address_denies_private_addresses():
    with pytest.raises(SourceError, match="address_denied"):
        await public_address("127.0.0.1", 443)
