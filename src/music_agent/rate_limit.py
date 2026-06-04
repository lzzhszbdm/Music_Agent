from __future__ import annotations

from collections import defaultdict, deque
import time

from fastapi import HTTPException


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def enforce(self, *, key: str, limit: int, window_seconds: int, detail: str) -> None:
        now = time.time()
        window_start = now - window_seconds
        queue = self._events[key]
        while queue and queue[0] < window_start:
            queue.popleft()
        if len(queue) >= limit:
            raise HTTPException(status_code=429, detail=detail)
        queue.append(now)
