from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class MediaItem:
    url: str
    kind: str = "image"
    alt: str = ""
    width: int | None = None
    height: int | None = None


@dataclass(slots=True)
class CommentItem:
    author: str
    text: str
    likes: int = 0
    floor: str = ""
    avatar: str = ""
    created_at: str = ""
    badge: str = ""
    ip_location: str = ""


@dataclass(slots=True)
class ContentBlock:
    kind: str
    text: str = ""
    url: str = ""
    alt: str = ""


@dataclass(slots=True)
class NormalizedDoc:
    doc_id: str
    platform: str
    url: str
    canonical_url: str
    title: str = ""
    author: str = ""
    published_at: str = ""
    summary: str = ""
    text: str = ""
    blocks: list[ContentBlock] = field(default_factory=list)
    media: list[MediaItem] = field(default_factory=list)
    comments: list[CommentItem] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    is_list: bool = False
    floor_target: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "NormalizedDoc":
        return cls(
            **{
                key: value.get(key, default)
                for key, default in {
                    "doc_id": "",
                    "platform": "",
                    "url": "",
                    "canonical_url": "",
                    "title": "",
                    "author": "",
                    "published_at": "",
                    "summary": "",
                    "text": "",
                    "is_list": False,
                    "floor_target": "",
                }.items()
            },
            blocks=[ContentBlock(**item) for item in value.get("blocks", [])],
            media=[MediaItem(**item) for item in value.get("media", [])],
            comments=[CommentItem(**item) for item in value.get("comments", [])],
            metadata=dict(value.get("metadata") or {}),
        )
