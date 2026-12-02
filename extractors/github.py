from __future__ import annotations

import base64
import binascii
import re
from urllib.parse import quote, urlsplit

from ..models import CommentItem
from ..network import SourceError
from .base import document

PROBE = "https://api.github.com/repos/Mai-with-u/MaiBot"
SHIELDS_BADGE = r"!\[[^\]\n]*\]\(https?://(?:img\.)?shields\.io/[^)\n]+\)"
README_DECORATION = re.compile(rf"<!--.*?-->|\[{SHIELDS_BADGE}\]\([^\n)]*\)|{SHIELDS_BADGE}", re.S | re.I)


_ASSOC_BADGES = {"OWNER": "Owner", "MEMBER": "Member", "CONTRIBUTOR": "Contributor"}


async def extract(target, network, base="https://api.github.com", token="", comments=5):
    parts = urlsplit(target.url).path.strip("/").split("/")
    if len(parts) < 2 or any(
        not re.fullmatch(r"[A-Za-z0-9_.-]+", item) or item in {".", ".."} for item in parts[:2]
    ):
        raise SourceError("unsupported_github_path")
    owner, repo = parts[:2]
    repo = repo.removesuffix(".git")
    prefix = f"/repos/{owner}/{repo}"
    headers = {"Accept": "application/vnd.github+json"}
    if token and base.rstrip("/") == "https://api.github.com":
        headers["Authorization"] = "Bearer " + token
    host = urlsplit(base).hostname

    async def get(path):
        return (
            await network.fetch(
                "github", base.rstrip("/") + path, headers=headers, allowed=lambda value: value == host
            )
        ).json()

    route = parts[2:]
    root = await get(prefix)
    if (
        not isinstance(root, dict)
        or root.get("private") is not False
        or root.get("visibility", "public") != "public"
    ):
        raise SourceError("repository_not_public")
    metadata = {
        "content_kind": "github",
        "stars": root.get("stargazers_count"),
        "forks": root.get("forks_count"),
        "language": root.get("language"),
        "license": (root.get("license") or {}).get("spdx_id"),
        "updated_at": root.get("updated_at"),
    }
    owner_avatar = (root.get("owner") or {}).get("avatar_url") or ""
    if owner_avatar:
        metadata["author_avatar"] = owner_avatar
    topics = root.get("topics")
    if isinstance(topics, list) and topics:
        metadata["topics"] = [str(item) for item in topics[:5] if isinstance(item, str)]
    if not route or route[0] in {"blob", "tree"} and route[-1].lower().startswith("readme"):
        metadata["kind"] = "repo"
        readme = ""
        try:
            endpoint = prefix + "/readme"
            if len(route) > 2:
                endpoint += "?ref=" + quote(route[1], safe="")
            data = await get(endpoint)
            decoded = base64.b64decode(data.get("content", "")).decode("utf-8", "replace")
            readme = README_DECORATION.sub("", decoded).strip()
        except (SourceError, binascii.Error, TypeError):
            pass
        if not route:
            try:
                langs = await get(prefix + "/languages")
                if isinstance(langs, dict):
                    valid = [(str(k), v) for k, v in langs.items() if isinstance(v, int) and v > 0]
                    total = sum(v for _, v in valid)
                    if total > 0:
                        bars = [
                            {"name": name, "pct": round(size * 100 / total, 1)}
                            for name, size in sorted(valid, key=lambda pair: pair[1], reverse=True)[:6]
                        ]
                        bars = [item for item in bars if item["pct"] >= 0.5]
                        if bars:
                            metadata["language_bars"] = bars
            except (SourceError, OSError, TimeoutError, ValueError, TypeError):
                pass
        description = (root.get("description") or "").strip()
        if description and not route:
            metadata["description"] = description
        return document(
            target,
            title=root.get("full_name") or f"{owner}/{repo}",
            author=owner,
            text="\n\n".join(filter(None, [description, readme])) if not route else readme or description,
            metadata=metadata,
        )
    if route[0] in {"issues", "pulls", "pull", "releases"} and len(route) == 1:
        collection = "pulls" if route[0] == "pull" else route[0]
        metadata["kind"] = "list"
        items = await get(f"{prefix}/{collection}?per_page=8")
        return document(
            target,
            title=f"{owner}/{repo} · {collection}",
            author=owner,
            is_list=True,
            text="\n".join(
                f"• {item.get('title') or item.get('name') or item.get('tag_name') or ''}"
                for item in items[:8]
            ),
            metadata=metadata,
        )
    if route[0] == "releases" and (route[1] in {"tag", "latest"}):
        release_path = "latest" if route[1] == "latest" else "tags/" + quote("/".join(route[2:]), safe="")
        data = await get(f"{prefix}/releases/{release_path}")
        metadata["kind"] = "release"
        metadata["tag"] = data.get("tag_name")
        release_avatar = (data.get("author") or {}).get("avatar_url") or ""
        if release_avatar:
            metadata["author_avatar"] = release_avatar
        return document(
            target,
            title=data.get("name") or data.get("tag_name") or repo,
            author=(data.get("author") or {}).get("login", owner),
            published_at=data.get("published_at") or "",
            text=data.get("body") or "",
            metadata=metadata,
        )
    if route[0] not in {"issues", "pull"} or not re.fullmatch(r"[0-9]+", route[1]):
        raise SourceError("unsupported_github_path")
    number = route[1]
    endpoint = "pulls" if route[0] == "pull" else "issues"
    row = await get(f"{prefix}/{endpoint}/{number}")
    merged = route[0] == "pull" and bool(row.get("merged"))
    state = "merged" if merged else row.get("state")
    metadata.update(
        kind="pr" if route[0] == "pull" else "issue",
        number=number,
        state=state,
        merged=merged,
    )
    user_avatar = (row.get("user") or {}).get("avatar_url") or ""
    if user_avatar:
        metadata["author_avatar"] = user_avatar
    labels = [
        str(lbl["name"]) for lbl in (row.get("labels") or [])[:4] if isinstance(lbl, dict) and lbl.get("name")
    ]
    if labels:
        metadata["labels"] = labels
    if row.get("comments") is not None:
        metadata["comments_count"] = row.get("comments")
    author = (row.get("user") or {}).get("login", "")
    published = row.get("created_at") or ""
    text = row.get("body") or ""
    replies = []
    floor = re.fullmatch(r"issuecomment-([0-9]+)", target.floor_target)
    if floor:
        comment = await get(f"{prefix}/issues/comments/{floor[1]}")
        expected = f"{prefix}/issues/{number}".lower()
        if urlsplit(comment.get("issue_url", "")).path.lower() != expected:
            raise SourceError("floor_unavailable")
        floor_avatar = (comment.get("user") or {}).get("avatar_url") or ""
        if floor_avatar:
            metadata["author_avatar"] = floor_avatar
        author, published, text = (
            (comment.get("user") or {}).get("login", ""),
            comment.get("created_at") or "",
            comment.get("body") or "",
        )
    elif target.floor_target:
        raise SourceError("floor_unavailable")
    elif comments and row.get("comments"):
        try:
            items = await get(f"{prefix}/issues/{number}/comments?per_page={min(comments, 10)}")
            replies = [
                CommentItem(
                    (item.get("user") or {}).get("login", ""),
                    (item.get("body") or "")[:900],
                    (item.get("reactions") or {}).get("total_count", 0),
                    avatar=(item.get("user") or {}).get("avatar_url") or "",
                    created_at=item.get("created_at") or "",
                    badge=_ASSOC_BADGES.get(str(item.get("author_association") or ""), ""),
                )
                for item in items
            ]
        except SourceError:
            pass
    return document(
        target,
        title=row.get("title") or repo,
        author=author,
        published_at=published,
        text=text,
        comments=replies,
        metadata=metadata,
    )
