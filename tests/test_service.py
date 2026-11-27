from unittest.mock import AsyncMock

import pytest
from deep_extract.config_models import Config
from deep_extract.detection import detect_links
from deep_extract.extractors import github
from deep_extract.network import Payload, SourceError
from deep_extract.plugin import Plugin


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
