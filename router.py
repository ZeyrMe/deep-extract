from __future__ import annotations

import asyncio
import math
import time
from collections import OrderedDict, defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(slots=True)
class Circuit:
    failures: int = 0
    open_until: float = 0.0


class RequestRouter:
    def __init__(
        self,
        *,
        group_dedupe_seconds: int = 180,
        cooldown_seconds: float = 5,
        interval_seconds: float = 1.5,
        circuit_seconds: float = 600,
    ):
        self.group_dedupe_seconds = group_dedupe_seconds
        self.cooldown_seconds = cooldown_seconds
        self.interval_seconds = interval_seconds
        self.circuit_seconds = circuit_seconds
        self._seen: OrderedDict[tuple[str, str], float] = OrderedDict()
        self._sessions: OrderedDict[str, float] = OrderedDict()
        self._last: defaultdict[str, float] = defaultdict(float)
        self._circuits: dict[str, Circuit] = {}
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._source_locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._pending: set[tuple[str, str]] = set()

    def seen(self, scope: str, doc_id: str) -> bool:
        previous = self._seen.get((scope, doc_id), -float("inf"))
        return time.monotonic() - previous < self.group_dedupe_seconds

    def duplicate(self, scope: str, doc_id: str) -> bool:
        if self.seen(scope, doc_id):
            return True
        self.record_sent(scope, doc_id)
        return False

    def claim_status(self, scope: str, doc_id: str) -> str | None:
        if self.seen(scope, doc_id):
            return "sent"
        if (scope, doc_id) in self._pending:
            return "pending"
        return None

    def claim(self, scope: str, doc_id: str) -> str:
        if status := self.claim_status(scope, doc_id):
            return status
        self._pending.add((scope, doc_id))
        return "claimed"

    def release(self, scope: str, doc_id: str) -> None:
        self._pending.discard((scope, doc_id))

    def record_sent(self, scope: str, doc_id: str) -> None:
        if self.seen(scope, doc_id):
            return
        key = (scope, doc_id)
        self._seen[key] = time.monotonic()
        self._seen.move_to_end(key)
        while len(self._seen) > 4096:
            self._seen.popitem(last=False)

    def session_stamp(self, session: str) -> float | None:
        return self._sessions.get(session)

    def release_session(self, session: str, stamp: float | None) -> None:
        if self._sessions.get(session) == stamp:
            self._sessions.pop(session, None)

    def cooling(self, session: str) -> bool:
        previous = self._sessions.get(session, -float("inf"))
        return time.monotonic() - previous < self.cooldown_seconds

    def record_session(self, session: str) -> None:
        self._sessions[session] = time.monotonic()
        self._sessions.move_to_end(session)
        while len(self._sessions) > 2048:
            self._sessions.popitem(last=False)

    def open_circuits(self):
        now = time.monotonic()
        rows = []
        for name, circuit in self._circuits.items():
            if circuit.open_until <= now:
                continue
            platform, _, source = name.partition(":")
            if "://" in source:
                source = urlsplit(source).hostname or "configured_source"
            rows.append(
                {
                    "source": f"{platform}:{source}",
                    "failures": circuit.failures,
                    "remaining_seconds": math.ceil(circuit.open_until - now),
                }
            )
        return rows

    async def run[Result](self, source: str, operation: Callable[[], Awaitable[Result]]) -> Result:
        async with self._source_locks[source]:
            circuit = self._circuits.setdefault(source, Circuit())
            if circuit.open_until > time.monotonic():
                raise RuntimeError("source_circuit_open")
            try:
                result = await operation()
            except (OSError, TimeoutError, RuntimeError) as exc:
                if str(exc) not in {
                    "floor_unavailable",
                    "repository_not_public",
                    "response_too_large",
                    "image_dimensions",
                    "video_duration_limit",
                    "address_denied",
                    "url_denied",
                    "redirect_denied",
                    "redirect_limit",
                    "redirect_downgrade",
                    "shortlink_unresolved",
                    "upstream_400",
                    "upstream_404",
                    "upstream_410",
                    "upstream_413",
                    "upstream_414",
                    "upstream_422",
                    "content_unavailable",
                    "content_removed",
                    "verification_required",
                    "login_required",
                    "javascript_required",
                } and not str(exc).startswith(("invalid_", "unsupported_")):
                    circuit.failures += 1
                    if circuit.failures >= 3:
                        circuit.open_until = time.monotonic() + self.circuit_seconds
                raise
            circuit.failures = 0
            circuit.open_until = 0
            return result

    async def pace(self, platform: str) -> None:
        async with self._locks[platform]:
            wait = self.interval_seconds - (time.monotonic() - self._last[platform])
            if wait > 0:
                await asyncio.sleep(wait)
            self._last[platform] = time.monotonic()
