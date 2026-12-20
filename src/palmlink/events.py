"""In-process pub/sub used to fan device events out to WebSocket clients."""

from __future__ import annotations

import asyncio
import contextlib
import time
from typing import Any


class EventBroker:
    """Fan out JSON events to any number of subscribers.

    Publishing never blocks: a slow client drops its oldest event instead of
    stalling the poller that produces device updates.
    """

    def __init__(self, max_queue: int = 100) -> None:
        self._max_queue = max_queue
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=self._max_queue)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    def publish(self, event_type: str, data: dict[str, Any]) -> None:
        event = {"type": event_type, "ts": time.time(), "data": data}
        for queue in list(self._subscribers):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):  # pragma: no cover
                    queue.get_nowait()
            with contextlib.suppress(asyncio.QueueFull):  # pragma: no cover
                queue.put_nowait(event)
