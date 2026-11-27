from __future__ import annotations

import json
import os
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock
from typing import Any

from .models import NormalizedDoc


class CacheStore:
    def __init__(self, root: Path, ttl_seconds: int = 3600, max_bytes: int = 500 * 1024 * 1024):
        self.root = root
        self.ttl_seconds = max(60, ttl_seconds)
        self.max_bytes = max(1024 * 1024, max_bytes)
        self.lock = RLock()
        for name in ("docs", "media", "cards", "grids", "aliases", "summaries"):
            (root / name).mkdir(parents=True, exist_ok=True)

    def _safe_doc_id(self, doc_id: str) -> str:
        if (
            not doc_id
            or len(doc_id) > 128
            or any(
                char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
                for char in doc_id
            )
        ):
            raise ValueError("invalid cache key")
        return doc_id

    def get_doc(self, doc_id: str) -> NormalizedDoc | None:
        try:
            data = self.read("docs", doc_id, "json")
            return NormalizedDoc.from_dict(json.loads(data)) if data else None
        except (OSError, ValueError, TypeError, AttributeError):
            return None

    def put_doc(self, doc: NormalizedDoc) -> None:
        self.write("docs", doc.doc_id, "json", json.dumps(doc.to_dict(), ensure_ascii=False).encode())

    def read(self, category, key, suffix):
        path = self.root / category / f"{self._safe_doc_id(key)}.{suffix}"
        with self.lock:
            try:
                stat = path.stat()
                if time.time() - stat.st_mtime > self.ttl_seconds:
                    path.unlink(missing_ok=True)
                    return None
                data = path.read_bytes()
                os.utime(path, (time.time(), stat.st_mtime))
                return data
            except FileNotFoundError:
                return None

    def write(self, category, key, suffix, data):
        path = self.root / category / f"{self._safe_doc_id(key)}.{suffix}"
        if len(data) > self.max_bytes:
            return
        with self.lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._prune(self.max_bytes - len(data))
            with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
                temp = Path(temporary.name)
                try:
                    temporary.write(data)
                    temporary.close()
                    os.replace(temp, path)
                finally:
                    temp.unlink(missing_ok=True)

    def clear(self) -> None:
        with self.lock:
            for path in self.root.rglob("*"):
                if path.is_file():
                    path.unlink(missing_ok=True)

    def prune(self) -> None:
        with self.lock:
            self._prune(self.max_bytes)

    def _prune(self, maximum):
        now = time.time()
        files = []
        total = 0
        for path in self.root.rglob("*"):
            if not path.is_file():
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            if now - stat.st_mtime > self.ttl_seconds:
                path.unlink(missing_ok=True)
                continue
            total += stat.st_size
            files.append((stat.st_atime_ns, stat.st_size, path))
        for _, size, path in sorted(files):
            if total <= maximum:
                break
            path.unlink(missing_ok=True)
            total -= size

    def stats(self) -> dict[str, Any]:
        with self.lock:
            files = [path for path in self.root.rglob("*") if path.is_file()]
            return {"files": len(files), "bytes": sum(path.stat().st_size for path in files)}
