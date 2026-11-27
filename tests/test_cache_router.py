import asyncio

from deep_extract.cache_store import CacheStore
from deep_extract.models import NormalizedDoc
from deep_extract.router import RequestRouter


def test_cache_roundtrip_and_prune(tmp_path):
    store = CacheStore(tmp_path / "cache")
    doc = NormalizedDoc("abc_1", "github", "https://github.com/a/b", "https://github.com/a/b", title="ok")
    store.put_doc(doc)
    assert store.get_doc("abc_1").title == "ok"
    store.clear()
    assert store.get_doc("abc_1") is None


def test_router_deduplicates_and_opens_circuit():
    async def fail():
        raise OSError("offline")

    async def run():
        router = RequestRouter(interval_seconds=0)
        assert not router.duplicate("g", "d")
        assert router.duplicate("g", "d")
        for _ in range(3):
            try:
                await router.run("source", fail)
            except OSError:
                pass
        try:
            await router.run("source", lambda: asyncio.sleep(0, result=True))
        except RuntimeError as exc:
            assert str(exc) == "source_circuit_open"
        else:
            raise AssertionError("circuit did not open")

    asyncio.run(run())
