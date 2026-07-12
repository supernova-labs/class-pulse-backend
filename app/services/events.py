"""In-memory pub/sub for question-stream updates.

Single-process only: subscribers and publishers must live in the same worker.
On Cloud Run this means pinning to one instance, or swapping this module for a
shared broker (Redis / Postgres LISTEN-NOTIFY) when scaling out.
"""

import asyncio
from collections import defaultdict

# session code (canonical, as stored) -> set of subscriber queues
_subscribers: dict[str, set[asyncio.Queue[None]]] = defaultdict(set)


def subscribe(code: str) -> asyncio.Queue[None]:
    queue: asyncio.Queue[None] = asyncio.Queue()
    _subscribers[code].add(queue)
    return queue


def unsubscribe(code: str, queue: asyncio.Queue[None]) -> None:
    subscribers = _subscribers.get(code)
    if subscribers is None:
        return
    subscribers.discard(queue)
    if not subscribers:
        _subscribers.pop(code, None)


def publish(code: str) -> None:
    # wake every subscriber; the stream re-queries fresh state on each nudge
    for queue in _subscribers.get(code, ()):
        queue.put_nowait(None)
