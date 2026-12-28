import asyncio
import threading
import weakref
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.memory.drop_input_early import AlreadyTaken, Handoff
from velopt.memory.drop_input_early.baseline import Kept


class Payload(bytearray):
    """Can be watched through a weak reference."""


async def inner(holder, seen, alive):
    size = len(holder.take())
    seen.append(alive() is None)  # the wait would begin here
    await asyncio.sleep(0)
    return size


async def outer(holder, seen, alive):
    """A caller that still refers to the holder during the wait."""
    size = await inner(holder, seen, alive)
    return size, holder


@pytest.mark.parametrize(("holder", "gone"), [(Handoff, True), (Kept, False)])
def test_the_input_is_gone_before_the_wait_begins(holder, gone):
    async def scenario():
        payload = Payload(1000)
        alive, held, seen = weakref.ref(payload), holder(payload), []
        del payload
        assert alive() is not None
        size, _ = await outer(held, seen, alive)
        return size, seen

    size, seen = asyncio.run(asyncio.wait_for(scenario(), 5))
    assert size == 1000 and seen == [gone]


@pytest.mark.parametrize("value", [None, 0, "", [], b"x", (1, 2)])
def test_a_value_is_taken_once(value):
    held = Handoff(value)
    assert held.holding
    assert held.take() is value
    assert not held.holding
    for _ in range(2):
        with pytest.raises(AlreadyTaken):
            held.take()


def test_a_retry_reads_the_input_again():
    loads = []

    def load():
        loads.append(Payload(b"again"))
        return loads.pop()

    held = Handoff(Payload(b"first"), reload=load)
    assert held.take() == b"first" and held.take() == b"again" and held.take() == b"again"
    assert not held.holding

    counted = []
    lazy = Handoff(reload=lambda: counted.append(1) or "loaded")
    assert not lazy.holding and counted == []
    assert lazy.take() == "loaded" and counted == [1]


def test_the_input_is_gone_between_a_failure_and_the_retry():
    payloads = []

    def load():
        payload = Payload(1000)
        payloads.append(weakref.ref(payload))
        return payload

    async def scenario():
        held, answers = Handoff(reload=load), []
        for attempt in range(3):
            failed = False
            try:
                size = len(held.take())
                if attempt < 2:
                    raise OSError("service away")
                answers.append(size)
            except OSError:
                failed = True
            assert payloads[-1]() is None
            if failed:
                await asyncio.sleep(0)
        return answers

    assert asyncio.run(asyncio.wait_for(scenario(), 5)) == [1000]
    assert len(payloads) == 3


def test_cancelling_the_wait_leaves_nothing_behind():
    async def scenario():
        payload = Payload(1000)
        alive, held, never = weakref.ref(payload), Handoff(payload), asyncio.Event()
        del payload
        started = asyncio.Event()

        async def work():
            len(held.take())
            started.set()
            await never.wait()

        task = asyncio.create_task(work())
        await started.wait()
        assert alive() is None
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        with pytest.raises(AlreadyTaken):
            held.take()

    asyncio.run(asyncio.wait_for(scenario(), 5))


def test_an_error_of_the_loader_passes_through():
    def load():
        raise FileNotFoundError("the upload has expired")

    held = Handoff("first", reload=load)
    held.take()
    with pytest.raises(FileNotFoundError, match="expired"):
        held.take()


def test_a_holder_without_a_value_or_loader_is_refused():
    with pytest.raises(ValueError, match="value"):
        Handoff()


def test_only_one_thread_gets_the_value():
    workers = 8
    together = threading.Barrier(workers, timeout=5)
    held = [Handoff(n) for n in range(50)]

    def work(_):
        won = 0
        for one in held:
            together.wait()
            try:
                one.take()
                won += 1
            except AlreadyTaken:
                continue
        return won

    with ThreadPoolExecutor(workers) as threads:
        assert sum(threads.map(work, range(workers), timeout=20)) == len(held)
