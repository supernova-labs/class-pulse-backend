import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

# In-process pub/sub keyed by session code, carrying invalidation only — never data
# and never a database query. Reaches only the sockets served by this process:
# --max-instances=1 caps instances per revision, not globally, so during a rolling
# deploy sockets left on the old revision stop hearing publishes (ADR 0008).
_subscribers: dict[str, set[asyncio.Queue[None]]] = {}


@asynccontextmanager
async def subscribe(code: str) -> AsyncIterator[asyncio.Queue[None]]:
    queue: asyncio.Queue[None] = asyncio.Queue(maxsize=1)
    _subscribers.setdefault(code, set()).add(queue)
    try:
        yield queue
    finally:
        listeners = _subscribers.get(code)
        if listeners is not None:
            listeners.discard(queue)
            if not listeners:
                del _subscribers[code]


def publish(code: str) -> None:
    for queue in _subscribers.get(code, ()):
        # the signal is idempotent: a pending one already says "changed", so
        # dropping this one coalesces without losing information
        with suppress(asyncio.QueueFull):
            queue.put_nowait(None)
