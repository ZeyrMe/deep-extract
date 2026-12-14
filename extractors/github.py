from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import re
from urllib.parse import quote, urlsplit

from ..models import CommentItem
from ..network import SourceError
from .base import document

PROBE = "https://api.github.com/repos/Mai-with-u/MaiBot"
SHIELDS_BADGE = r"!\[[^\]\n]*\]\(https?://(?:img\.)?shields\.io/[^)\n]+\)"
README_DECORATION = re.compile(rf"<!--.*?-->|\[{SHIELDS_BADGE}\]\([^\n)]*\)|{SHIELDS_BADGE}", re.S | re.I)
_BADGE_HOST_RE = (
    r"https?://(?:[^\s\"'>]*\.)?"
    r"(?:shields\.io|badgen\.net|star-history\.com|codecov\.io|coveralls\.io)"
    r"[^\s\"'>]*"
)
_BADGE_PICTURE_RE = re.compile(
    rf"<picture\b[^>]*>[\s\S]*?(?:{_BADGE_HOST_RE}|badge\.svg)[\s\S]*?</picture>",
    re.I,
)
_BADGE_IMG_LINK_RE = re.compile(
    rf"<a\b[^>]*>\s*(?:<img\b[^>]*?(?:{_BADGE_HOST_RE}|/badge\.svg)[^>]*>\s*)+</a>",
    re.I,
)
_BADGE_IMG_RE = re.compile(
    rf"<img\b[^>]*?(?:{_BADGE_HOST_RE}|/badge\.svg)[^>]*>",
    re.I,
)
_DECOR_HTML_TAG_RE = re.compile(r"</?(?:div|p|picture|source|center)\b[^>]*>", re.I)
_BR_TAG_RE = re.compile(r"<br\s*/?>", re.I)
_LINE_ANCHOR_RE = re.compile(r"^L([0-9]+)(?:-L?([0-9]+))?$", re.I)

_ASSOC_BADGES = {"OWNER": "Owner", "MEMBER": "Member", "CONTRIBUTOR": "Contributor"}
_FILE_LANG_MAP = {
    ".py": "python",
    ".pyi": "python",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".js": "javascript",
    ".jsx": "jsx",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "bash",
    ".json": "json",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".md": "markdown",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "scss",
    ".sql": "sql",
    ".vue": "vue",
    ".svelte": "svelte",
}
_MAX_CODE_BYTES = 350_000
_MAX_CODE_CHARS = 120_000


def repo_cache_key(owner: str, repo: str, slot: str) -> str:
    digest = hashlib.sha256(f"{owner}/{repo}".lower().encode()).hexdigest()[:24]
    return f"gh_{slot}_{digest}"


def read_repo_cache(cache, owner: str, repo: str, slot: str) -> str:
    if cache is None or not owner or not repo:
        return ""
    try:
        raw = cache.read("summaries", repo_cache_key(owner, repo, slot), "txt")
        return raw.decode("utf-8", "replace") if raw else ""
    except (OSError, ValueError):
        return ""


def write_repo_cache(cache, owner: str, repo: str, slot: str, text: str) -> None:
    if cache is None or not owner or not repo or not text:
        return
    try:
        cache.write("summaries", repo_cache_key(owner, repo, slot), "txt", text.encode("utf-8"))
    except (OSError, ValueError):
        pass


def clean_readme(raw: str) -> str:
    cleaned = README_DECORATION.sub("", raw or "")
    cleaned = _BADGE_PICTURE_RE.sub("", cleaned)
    cleaned = _BADGE_IMG_LINK_RE.sub("", cleaned)
    cleaned = _BADGE_IMG_RE.sub("", cleaned)
    cleaned = _BR_TAG_RE.sub("\n", cleaned)
    cleaned = _DECOR_HTML_TAG_RE.sub("", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _infer_file_lang(file_path: str) -> str:
    name = file_path.rsplit("/", 1)[-1]
    lower = name.lower()
    if lower in {"dockerfile", "containerfile"}:
        return "docker"
    if lower == "makefile":
        return "makefile"
    if "." in lower:
        ext = "." + lower.rsplit(".", 1)[-1]
        return _FILE_LANG_MAP.get(ext, ext.lstrip("."))
    return ""


def _parse_line_anchor(fragment: str) -> tuple[int, int] | None:
    match = _LINE_ANCHOR_RE.fullmatch(fragment or "")
    if not match:
        return None
    start = max(1, int(match[1]))
    end = max(1, int(match[2])) if match[2] else start
    if start > end:
        start, end = end, start
    return start, end


def route_kind(parts, floor_target=""):
    if len(parts) < 2 or any(item in {"", ".", ".."} for item in parts):
        return None
    if not all(re.fullmatch(r"[A-Za-z0-9_.-]+", item) for item in parts[:2]) or parts[1] == ".git":
        return None
    route = parts[2:]
    if not route:
        return "repo"
    if route[0] in {"blob", "tree"} and len(route) >= 3:
        if route[-1].lower().startswith("readme"):
            return "repo"
        return "file" if route[0] == "blob" else None
    if len(route) == 1 and route[0] in {"issues", "pulls", "pull", "releases"}:
        return "list"
    if route == ["releases", "latest"] or (route[:2] == ["releases", "tag"] and len(route) >= 3):
        return "release"
    if len(route) < 2 or not re.fullmatch(r"[0-9]+", route[1]) or not route[1].strip("0"):
        return None
    if floor_target and not re.fullmatch(r"issuecomment-[0-9]+", floor_target):
        return None
    if route[0] == "issues" and len(route) == 2:
        return "issue"
    if route[0] == "pull" and (
        len(route) == 2
        or re.fullmatch(r"checks|changes|(?:commits|files)(?:/[a-fA-F0-9]+)?", "/".join(route[2:]))
    ):
        return "pr"
    return None


async def extract(target, network, base="https://api.github.com", token="", comments=5, cache=None):
    parts = urlsplit(target.url).path.removeprefix("/").rstrip("/").split("/")
    kind = route_kind(parts, target.floor_target)
    if not kind:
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
    repo_desc = (root.get("description") or "").strip()
    metadata = {
        "content_kind": "github",
        "kind": kind,
        "repo_slug": f"{owner}/{repo}",
        "stars": root.get("stargazers_count"),
        "forks": root.get("forks_count"),
        "language": root.get("language"),
        "license": (root.get("license") or {}).get("spdx_id"),
        "updated_at": root.get("updated_at"),
    }
    if repo_desc:
        metadata["repo_description"] = repo_desc
    owner_avatar = (root.get("owner") or {}).get("avatar_url") or ""
    if owner_avatar:
        metadata["author_avatar"] = owner_avatar
    topics = root.get("topics")
    if isinstance(topics, list) and topics:
        metadata["topics"] = [str(item) for item in topics[:5] if isinstance(item, str)]

    async def _attach_repo_context():
        if cache is None:
            return
        if await asyncio.to_thread(read_repo_cache, cache, owner, repo, "summary"):
            return
        cached_readme = await asyncio.to_thread(read_repo_cache, cache, owner, repo, "readme")
        if cached_readme:
            metadata["repo_readme_excerpt"] = cached_readme
            return
        try:
            data = await get(prefix + "/readme")
            decoded = base64.b64decode(data.get("content", "")).decode("utf-8", "replace")
            excerpt = clean_readme(decoded)[:3000]
            if excerpt:
                await asyncio.to_thread(write_repo_cache, cache, owner, repo, "readme", excerpt)
                metadata["repo_readme_excerpt"] = excerpt
        except (SourceError, binascii.Error, TypeError, OSError, TimeoutError):
            pass

    if kind == "repo":
        readme = ""
        try:
            endpoint = prefix + "/readme"
            if len(route) > 2:
                endpoint += "?ref=" + quote(route[1], safe="")
            data = await get(endpoint)
            decoded = base64.b64decode(data.get("content", "")).decode("utf-8", "replace")
            readme = clean_readme(decoded)
        except (SourceError, binascii.Error, TypeError):
            pass
        if readme and cache is not None:
            await asyncio.to_thread(write_repo_cache, cache, owner, repo, "readme", readme[:3000])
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
        if repo_desc and not route:
            metadata["description"] = repo_desc
        return document(
            target,
            title=root.get("full_name") or f"{owner}/{repo}",
            author=owner,
            text="\n\n".join(filter(None, [repo_desc, readme])) if not route else readme or repo_desc,
            metadata=metadata,
        )
    if kind == "file":
        ref = route[1]
        file_path = "/".join(route[2:])
        encoded_path = quote(file_path, safe="/")
        data = await get(f"{prefix}/contents/{encoded_path}?ref={quote(ref, safe='')}")
        if not isinstance(data, dict) or data.get("type") != "file":
            raise SourceError("unsupported_github_path")
        size = int(data.get("size") or 0)
        if size > _MAX_CODE_BYTES or data.get("encoding") != "base64" or not data.get("content"):
            raise SourceError("file_too_large")
        try:
            raw_bytes = base64.b64decode(data["content"])
        except (binascii.Error, TypeError, ValueError) as exc:
            raise SourceError("file_unavailable") from exc
        if b"\x00" in raw_bytes[:8192]:
            raise SourceError("binary_file")
        code_text = raw_bytes.decode("utf-8", "replace")[:_MAX_CODE_CHARS]
        line_count = len(code_text.splitlines()) or (1 if code_text else 0)
        metadata.update(
            file_path=file_path,
            file_ref=ref,
            file_lang=_infer_file_lang(file_path),
            line_count=line_count,
        )
        if line_range := _parse_line_anchor(urlsplit(target.url).fragment):
            metadata["line_start"] = min(line_range[0], max(1, line_count))
            metadata["line_end"] = min(line_range[1], max(1, line_count))
        await _attach_repo_context()
        return document(
            target,
            title=file_path.rsplit("/", 1)[-1],
            author=owner,
            text=code_text,
            metadata=metadata,
        )
    if kind == "list":
        collection = "pulls" if route[0] == "pull" else route[0]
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
    if kind == "release":
        release_path = "latest" if route[1] == "latest" else "tags/" + quote("/".join(route[2:]), safe="")
        data = await get(f"{prefix}/releases/{release_path}")
        metadata["tag"] = data.get("tag_name")
        release_avatar = (data.get("author") or {}).get("avatar_url") or ""
        if release_avatar:
            metadata["author_avatar"] = release_avatar
        await _attach_repo_context()
        return document(
            target,
            title=data.get("name") or data.get("tag_name") or repo,
            author=(data.get("author") or {}).get("login", owner),
            published_at=data.get("published_at") or "",
            text=data.get("body") or "",
            metadata=metadata,
        )
    number = route[1]
    endpoint = "pulls" if kind == "pr" else "issues"
    row = await get(f"{prefix}/{endpoint}/{number}")
    merged = kind == "pr" and bool(row.get("merged"))
    state = "merged" if merged else row.get("state")
    metadata.update(
        number=number,
        state=state,
        merged=merged,
    )
    if kind == "pr":
        for stat_key in ("additions", "deletions", "changed_files"):
            val = row.get(stat_key)
            if isinstance(val, int):
                metadata[stat_key] = val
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
        metadata["parent_title"] = row.get("title") or repo
        metadata["is_floor"] = True
        author, published, text = (
            (comment.get("user") or {}).get("login", ""),
            comment.get("created_at") or "",
            comment.get("body") or "",
        )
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
    await _attach_repo_context()
    return document(
        target,
        title=row.get("title") or repo,
        author=author,
        published_at=published,
        text=text,
        comments=replies,
        metadata=metadata,
    )
