from urllib.parse import urlsplit

from ..network import SourceError
from .base import article


async def extract(target, network, source):
    parts = urlsplit(target.url)
    components = parts.path.strip("/").split("/")
    if (
        len(components) != 2
        or components[0] != "feed"
        or not components[1].isascii()
        or not components[1].isdigit()
    ):
        raise SourceError("unsupported_coolapk_path")
    host = "www.coolapk1s.com" if source == "coolapk1s" else "www.coolapk.com"
    response = await network.fetch(
        "coolapk", f"https://{host}{parts.path}", allowed=lambda value: value == host
    )
    doc = article(target, response, selectors="article, .feed-content, main")
    doc.metadata.update(social=True, source=source)
    return doc
