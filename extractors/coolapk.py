from urllib.parse import urlsplit

from ..models import CommentItem
from ..network import SourceError
from .base import article, soup_for


async def extract(target, network, source, comments=5):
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
    if comments:
        soup = soup_for(response.body)
        for row in soup.select(".comment-item, .reply-item, [data-comment-id]", limit=comments):
            body = row.select_one(".comment-content, .reply-content, .message")
            if body:
                author = row.select_one(".username, .author, [rel=author]")
                doc.comments.append(
                    CommentItem(
                        author.get_text(" ", strip=True) if author else "",
                        body.get_text(" ", strip=True)[:900],
                    )
                )
    doc.metadata.update(social=True, source=source)
    return doc
