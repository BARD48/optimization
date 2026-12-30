import asyncio
import random

import pytest

from velopt.caching.proven_fresh_snapshot import ProvenSnapshot
from velopt.caching.proven_fresh_snapshot.baseline import ReadEachTime


class Source:
    """A versioned value and an ordered channel whose messages wait until they are delivered."""

    def __init__(self):
        self.now = 0.0
        self.version = 1
        self.reads = 0
        self.error = None
        self.send_error = None
        self.gate = asyncio.Event()
        self.gate.set()
        self.messages = []
        self.snapshot = None

    async def read(self):
        self.reads += 1
        version = self.version
        await self.gate.wait()
        if self.error:
            raise self.error
        return version, f"value {version}"

    async def send(self, marker):
        if self.send_error:
            raise self.send_error
        self.messages.append(("marker", marker))

    def change(self):
        self.version += 1
        self.messages.append(("change", self.version))

    def deliver(self, count=None):
        for _ in range(len(self.messages) if count is None else count):
            kind, number = self.messages.pop(0)
            if kind == "marker":
                self.snapshot.marker_returned(number)
            else:
                self.snapshot.changed(number)

    async def beat(self):
        await self.snapshot.beat()
        self.deliver()


async def settle():
    for _ in range(6):
        await asyncio.sleep(0)


def run(scenario, *, up=True, max_age=5):
    problems = []

    async def main():
        asyncio.get_running_loop().set_exception_handler(lambda _, c: problems.append(c))
        source = Source()
        async with ProvenSnapshot(
            source.read, source.send, max_age=max_age, clock=lambda: source.now
        ) as source.snapshot:
            if up:
                source.snapshot.channel_up()
            await asyncio.wait_for(scenario(source, source.snapshot), 5)
        await settle()
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(main())
    assert problems == []


def test_heartbeats_keep_the_snapshot_proven():
    async def scenario(source, snapshot):
        assert snapshot.greatest_age() is None
        for source.now in range(100):
            await source.beat()
            assert await snapshot.get() == "value 1"
            assert snapshot.greatest_age() == 0
        assert source.reads == 1

    run(scenario)


def test_past_the_greatest_age_it_is_read_again():
    async def scenario(source, snapshot):
        await snapshot.get()
        source.now = 5
        await snapshot.get()
        assert snapshot.greatest_age() == 5 and source.reads == 1
        source.now = 5.1
        await snapshot.get()
        assert snapshot.greatest_age() == 0 and source.reads == 2

    run(scenario)


def test_the_age_counts_from_sending_the_marker():
    async def scenario(source, snapshot):
        await snapshot.get()
        source.now = 3
        await snapshot.beat()
        source.now = 7
        source.deliver()
        assert snapshot.greatest_age() == 4

    run(scenario)


def test_a_change_makes_the_next_request_read():
    async def scenario(source, snapshot):
        await snapshot.get()
        source.change()
        source.deliver()
        assert snapshot.greatest_age() is None
        assert await snapshot.get() == "value 2" and source.reads == 2
        assert await snapshot.get() == "value 2" and source.reads == 2

    run(scenario)


def test_a_marker_behind_a_change_proves_nothing_for_the_old_value():
    async def scenario(source, snapshot):
        await snapshot.get()
        source.now = 4
        source.change()
        await snapshot.beat()
        source.deliver()
        assert snapshot.greatest_age() is None
        assert await snapshot.get() == "value 2"

    run(scenario)


def test_late_and_repeated_notices_change_nothing():
    async def scenario(source, snapshot):
        source.version = 7
        await snapshot.get()
        for version in (3, 7, 6, 7):
            snapshot.changed(version)
        snapshot.marker_returned(12345)
        assert await snapshot.get() == "value 7" and source.reads == 1

    run(scenario)


def test_an_older_reading_never_replaces_a_newer_one():
    async def scenario(source, snapshot):
        source.version = 5
        assert await snapshot.get() == "value 5"
        source.now, source.version = 10, 4  # a replica that lags behind
        assert await snapshot.get() == "value 5"
        assert snapshot.greatest_age() == 10  # nothing new was proven
        source.version = 6
        assert await snapshot.get() == "value 6" and source.reads == 3

    run(scenario)


def test_a_notice_ahead_of_the_source_is_followed_until_the_source_has_it():
    async def scenario(source, snapshot):
        snapshot.changed(2)
        assert await snapshot.get() == "value 1" and snapshot.greatest_age() is None
        source.version = 2
        assert await snapshot.get() == "value 2" and snapshot.greatest_age() == 0
        await snapshot.get()
        assert source.reads == 2

    run(scenario)


def test_without_a_channel_every_request_reads():
    async def scenario(source, snapshot):
        for reads in (1, 2, 3):
            assert await snapshot.get() == "value 1" and source.reads == reads
        await snapshot.beat()
        assert source.messages == [] and snapshot.greatest_age() is None

    run(scenario, up=False)


def test_after_a_break_the_old_proof_and_old_markers_are_void():
    async def scenario(source, snapshot):
        await snapshot.get()
        source.now = 1
        await snapshot.beat()
        snapshot.channel_lost()
        source.version = 2  # nobody hears of this change
        source.deliver()
        assert snapshot.greatest_age() is None
        snapshot.channel_up()
        await source.beat()
        assert snapshot.greatest_age() is None  # a marker cannot prove what was missed
        assert await snapshot.get() == "value 2" and source.reads == 2
        source.now = 4
        await source.beat()
        assert snapshot.greatest_age() == 0

    run(scenario)


def test_a_read_from_before_the_subscription_is_not_extended_by_markers():
    async def scenario(source, snapshot):
        source.gate.clear()
        caller = asyncio.create_task(snapshot.get())
        await settle()
        source.version = 2  # after the reading, before the subscription: never announced
        source.now = 1
        snapshot.channel_up()
        source.gate.set()
        assert await caller == "value 1"
        source.now = 4
        await source.beat()
        assert snapshot.greatest_age() == 4  # from the read, not from the marker
        source.now = 5.5
        assert await snapshot.get() == "value 2"

    run(scenario, up=False)


def test_a_failed_marker_counts_as_a_lost_channel():
    async def scenario(source, snapshot):
        await snapshot.get()
        source.send_error = ConnectionError("gone")
        with pytest.raises(ConnectionError):
            await snapshot.beat()
        assert snapshot.greatest_age() is None
        await snapshot.get()
        assert source.reads == 2

    run(scenario)


def test_markers_that_never_return_do_not_pile_up():
    async def scenario(source, snapshot):
        for source.now in range(200):
            await snapshot.beat()
        assert len(snapshot._markers) <= 6

    run(scenario)


def test_callers_share_a_read_and_a_cancelled_one_disturbs_nobody():
    async def scenario(source, snapshot):
        source.gate.clear()
        callers = [asyncio.create_task(snapshot.get()) for _ in range(5)]
        await settle()
        callers[0].cancel()
        await settle()
        source.gate.set()
        assert await asyncio.gather(*callers[1:]) == ["value 1"] * 4 and source.reads == 1

    run(scenario)


def test_a_caller_who_knows_of_a_change_does_not_get_an_earlier_read():
    async def scenario(source, snapshot):
        source.gate.clear()
        early = asyncio.create_task(snapshot.get())
        await settle()
        source.change()
        source.deliver()
        late = asyncio.create_task(snapshot.get())
        await settle()
        source.gate.set()
        assert await late == "value 2" and source.reads == 2
        assert (await early) in ("value 1", "value 2")

    run(scenario)


def test_a_read_that_took_too_long_is_not_shared():
    async def scenario(source, snapshot):
        source.gate.clear()
        early = asyncio.create_task(snapshot.get())
        await settle()
        source.now = 6
        late = asyncio.create_task(snapshot.get())
        await settle()
        source.gate.set()
        assert await asyncio.gather(early, late) == ["value 1"] * 2 and source.reads == 2

    run(scenario)


def test_errors_reach_the_caller_and_the_next_one_tries_again():
    async def scenario(source, snapshot):
        await snapshot.get()
        source.now, source.error = 6, ConnectionError("down")
        with pytest.raises(ConnectionError, match="down"):
            await snapshot.get()
        source.error = None
        assert await snapshot.get() == "value 1" and source.reads == 3

    run(scenario)


def test_the_timer_goes_on_after_a_failure_until_it_is_cancelled():
    async def scenario(source, snapshot):
        waits = asyncio.Queue()
        naps = []

        async def sleep(seconds):
            naps.append(seconds)
            await waits.get()

        timer = asyncio.create_task(snapshot.run(2, sleep=sleep))
        await settle()
        assert len(source.messages) == 1
        source.send_error = ConnectionError("gone")
        waits.put_nowait(None)
        await settle()
        source.send_error = None
        snapshot.channel_up()
        waits.put_nowait(None)
        await settle()
        assert len(source.messages) == 2 and naps == [2, 2, 2]
        timer.cancel()
        await asyncio.wait({timer})
        assert timer.cancelled()

    run(scenario)


def test_closing_ends_a_running_read():
    async def scenario(source, snapshot):
        source.gate.clear()
        caller = asyncio.create_task(snapshot.get())
        await settle()
        await snapshot.aclose()
        for attempt in (caller, snapshot.get()):
            with pytest.raises(RuntimeError, match="closed"):
                await attempt
        await snapshot.aclose()

    run(scenario)


def test_no_answer_is_older_than_promised_whatever_the_channel_does():
    pick = random.Random(11)

    async def scenario(source, snapshot):
        history = [(0.0, 1)]  # when each version became the newest one
        usual = ReadEachTime(source.read)
        saved = 0
        for _ in range(1500):
            source.now += pick.uniform(0, 1.5)
            step = pick.random()
            if step < 0.15:
                source.change()
                history.append((source.now, source.version))
            elif step < 0.18:
                snapshot.channel_lost()
                source.messages.clear()
            elif step < 0.25:
                source.messages.clear()
                snapshot.channel_up()
            elif step < 0.5:
                await snapshot.beat()
            elif step < 0.8:
                source.deliver(pick.randint(0, len(source.messages)))
            before = source.reads
            answer = int((await snapshot.get()).split()[1])
            saved += source.reads == before
            newest_then = max(v for at, v in history if at <= source.now - 5 or v == 1)
            assert answer >= newest_then
            assert (await usual.get()) == f"value {source.version}"
        assert saved > 200

    run(scenario)


@pytest.mark.parametrize("max_age", [0, -1])
def test_a_wrong_age_is_refused(max_age):
    with pytest.raises(ValueError, match="max_age"):
        ProvenSnapshot(None, None, max_age=max_age)


@pytest.mark.parametrize("every", [0, 5, 6])
def test_a_timer_that_cannot_keep_the_proof_is_refused(every):
    async def scenario(source, snapshot):
        with pytest.raises(ValueError, match="every"):
            await snapshot.run(every)

    run(scenario)
