from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from .models import NormalizedDoc


class CacheStore:
    def __init__(self, root: Path, ttl_seconds: int = 3600, max_bytes: int = 500 * 1024 * 1024):
        self.root = root
        self.ttl_seconds = max(60, ttl_seconds)
        self.max_bytes = max(1024 * 1024, max_bytes)
        for name in ("docs", "media", "cards", "grids"):
            (root / name).mkdir(parents=True, exist_ok=True)

    def _safe_doc_id(self, doc_id: str) -> str:
        if not doc_id or any(
            char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for char in doc_id
        ):
            raise ValueError("invalid cache key")
        return doc_id

    def get_doc(self, doc_id: str) -> NormalizedDoc | None:
        path = self.root / "docs" / f"{self._safe_doc_id(doc_id)}.json"
        try:
            if time.time() - path.stat().st_mtime > self.ttl_seconds:
                path.unlink(missing_ok=True)
                return None
            return NormalizedDoc.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (FileNotFoundError, OSError, ValueError, json.JSONDecodeError, TypeError):
            return None

    def put_doc(self, doc: NormalizedDoc) -> None:
        path = self.root / "docs" / f"{self._safe_doc_id(doc.doc_id)}.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(doc.to_dict(), ensure_ascii=False), encoding="utf-8")
        os.replace(temp, path)
        self.prune()

    def clear(self) -> None:
        for path in self.root.rglob("*"):
            if path.is_file():
                path.unlink(missing_ok=True)

    def prune(self) -> None:
        now = time.time()
        files = []
        total = 0
        for path in self.root.rglob("*"):
            if not path.is_file():
                continue
            try:
                age = now - path.stat().st_mtime
                size = path.stat().st_size
            except OSError:
                continue
            if age > self.ttl_seconds:
                path.unlink(missing_ok=True)
                continue
            total += size
            files.append((path.stat().st_mtime, size, path))
        for _, size, path in sorted(files):
            if total <= self.max_bytes:
                break
            path.unlink(missing_ok=True)
            total -= size

    def stats(self) -> dict[str, Any]:
        files = [path for path in self.root.rglob("*") if path.is_file()]
        return {"files": len(files), "bytes": sum(path.stat().st_size for path in files)}
