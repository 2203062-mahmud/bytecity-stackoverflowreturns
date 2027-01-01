"""Keeps us below Byte City's request limit and sends urgent requests first."""

import asyncio
import heapq
import itertools
from collections import deque
from enum import IntEnum


class Priority(IntEnum):
    FREEZE = 0
    NORMAL = 1
    BACKGROUND = 2


class RateLimiter:
    """Allows `limit` requests in any period of `period` seconds."""

    def __init__(self, limit: int, period: float = 1.0) -> None:
        self._limit = limit
        self._period = period
        self._sent: deque[float] = deque()
        self._waiting: list[tuple[int, int, asyncio.Future[None]]] = []
        self._order = itertools.count()
        self._timer: asyncio.TimerHandle | None = None

    async def acquire(self, priority: Priority = Priority.NORMAL) -> None:
        turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        heapq.heappush(self._waiting, (priority, next(self._order), turn))
        self._release()
        await turn

    def _release(self) -> None:
        loop = asyncio.get_running_loop()
        now = loop.time()
        while self._sent and now - self._sent[0] >= self._period:
            self._sent.popleft()
        while self._waiting and len(self._sent) < self._limit:
            _, _, turn = heapq.heappop(self._waiting)
            if not turn.done():
                turn.set_result(None)
                self._sent.append(now)
        if self._waiting and self._timer is None:
            self._timer = loop.call_at(self._sent[0] + self._period, self._on_timer)

    def _on_timer(self) -> None:
        self._timer = None
        self._release()
