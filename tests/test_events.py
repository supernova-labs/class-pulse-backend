import asyncio

from app.services import events


async def test_publish_reaches_subscriber():
    async with events.subscribe("TW-0001") as queue:
        events.publish("TW-0001")
        assert queue.get_nowait() is None


async def test_publish_without_subscribers_is_a_no_op():
    events.publish("TW-0002")  # must not raise
    assert "TW-0002" not in events._subscribers


async def test_signals_coalesce_into_one_pending():
    async with events.subscribe("TW-0003") as queue:
        for _ in range(5):
            events.publish("TW-0003")
        assert queue.qsize() == 1
        queue.get_nowait()
        assert queue.empty()


async def test_subscriber_only_hears_its_own_code():
    async with events.subscribe("TW-0004") as mine, events.subscribe("TW-0005") as other:
        events.publish("TW-0004")
        assert mine.qsize() == 1
        assert other.empty()


async def test_several_subscribers_on_one_code_all_get_the_signal():
    async with events.subscribe("TW-0006") as first, events.subscribe("TW-0006") as second:
        events.publish("TW-0006")
        assert first.qsize() == 1
        assert second.qsize() == 1


async def test_unsubscribe_cleans_up_the_registry():
    async with events.subscribe("TW-0007"):
        assert len(events._subscribers["TW-0007"]) == 1
    assert "TW-0007" not in events._subscribers


async def test_unsubscribe_cleans_up_on_cancellation():
    started = asyncio.Event()

    async def subscriber() -> None:
        async with events.subscribe("TW-0008") as queue:
            started.set()
            await queue.get()

    task = asyncio.create_task(subscriber())
    await started.wait()
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert "TW-0008" not in events._subscribers
