from __future__ import annotations

import asyncio
import time
from collections import OrderedDict, defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass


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

    def duplicate(self, scope: str, doc_id: str) -> bool:
        now = time.monotonic()
        key = (scope, doc_id)
        previous = self._seen.get(key, -float("inf"))
        if now - previous < self.group_dedupe_seconds:
            return True
        self._seen[key] = now
        self._seen.move_to_end(key)
        while len(self._seen) > 4096:
            self._seen.popitem(last=False)
        return False

    def cooling(self, session: str) -> bool:
        now = time.monotonic()
        if now - self._sessions.get(session, -float("inf")) < self.cooldown_seconds:
            return True
        self._sessions[session] = now
        self._sessions.move_to_end(session)
        while len(self._sessions) > 2048:
            self._sessions.popitem(last=False)
        return False

    async def run[Result](self, source: str, operation: Callable[[], Awaitable[Result]]) -> Result:
        async with self._source_locks[source]:
            circuit = self._circuits.setdefault(source, Circuit())
            if circuit.open_until > time.monotonic():
                raise RuntimeError("source_circuit_open")
            try:
                result = await operation()
            except (OSError, TimeoutError, RuntimeError) as exc:
                if str(exc) not in {"floor_unavailable", "repository_not_public", "upstream_404"} and not str(
                    exc
                ).startswith(("invalid_", "unsupported_")):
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
