import asyncio

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import HubClosed, NotificationHub, signal  # noqa: E402
from velopt.database._postgres import run_async, scratch, unavailable  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch() as place:
        yield place
        assert place.none_left()


def run(work):
    async def limited():
        before = asyncio.all_tasks()
        await asyncio.wait_for(work, 20)
        assert asyncio.all_tasks() - before <= {asyncio.current_task()}

    return run_async(limited())


async def heard(subscription, reason):
    """Wait until ``subscription`` is woken for ``reason``."""
    while await subscription.wait() != reason:
        pass


def hub_for(db, connect=None, **options):
    options = {"poll_seconds": 1000, "first_pause": 0.01, "channel": db.name, **options}
    return NotificationHub(connect or db.connect_async, **options)


def test_a_signal_comes_with_the_commit_and_never_after_a_rollback(db):
    async def work():
        async with (
            await db.connect_async(autocommit=False) as writer,
            await db.connect_async() as other,
            hub_for(db) as hub,
            hub.subscribe("jobs") as jobs,
            hub.subscribe("marker") as marker,
        ):

            async def everything_sent_so_far_was_heard():
                await other.execute(*signal("marker", db.name))
                await heard(marker, "signal")

            await heard(jobs, "reconnect")
            await writer.execute(*signal("jobs", db.name))
            await everything_sent_so_far_was_heard()
            assert not jobs._woken.is_set()  # sent, but not committed
            await writer.commit()
            assert await jobs.wait() == "signal"
            await writer.execute(*signal("jobs", db.name))
            await writer.rollback()
            await everything_sent_so_far_was_heard()
            assert not jobs._woken.is_set()

    run(work())


def test_a_burst_is_one_wake_up_and_every_subscriber_of_the_topic_gets_it(db):
    async def work():
        async with (
            await db.connect_async() as writer,
            hub_for(db) as hub,
            hub.subscribe("jobs") as one,
            hub.subscribe("jobs") as two,
            hub.subscribe("marker") as marker,
        ):
            for subscription in (one, two, marker):
                await heard(subscription, "reconnect")
            for _ in range(50):
                await writer.execute(*signal("jobs", db.name))
            await writer.execute(*signal("marker", db.name))
            await heard(marker, "signal")
            assert [await one.wait(), await two.wait()] == ["signal", "signal"]
            assert not one._woken.is_set() and not two._woken.is_set()

    run(work())


def test_twenty_subscribers_use_one_connection_and_a_slow_one_delays_nobody(db):
    async def work():
        async with await db.connect_async() as writer, hub_for(db) as hub:
            async with contexts(hub.subscribe(f"topic {n % 5}") for n in range(20)) as all_of_them:
                for subscription in all_of_them:
                    await heard(subscription, "reconnect")
                assert db.sessions() == 2
                slow, *others = all_of_them  # the first one never looks again
                for n in range(5):
                    await writer.execute(*signal(f"topic {n}", db.name))
                assert {await subscription.wait() for subscription in others} == {"signal"}
                assert slow._woken.is_set()
            assert hub._subscriptions == {}

    run(work())


class contexts:
    """Enter many asynchronous contexts and leave all of them."""

    def __init__(self, many):
        self._many = list(many)

    async def __aenter__(self):
        return [await one.__aenter__() for one in self._many]

    async def __aexit__(self, *error):
        for one in reversed(self._many):
            await one.__aexit__(None, None, None)


def test_a_cut_connection_is_replaced_and_everybody_looks_again(db):
    async def work():
        opened, go_on = [], asyncio.Event()

        async def connect():
            opened.append(await db.connect_async())
            return opened[-1]

        async def sleep(seconds):
            await go_on.wait()

        async with (
            await db.connect_async() as writer,
            hub_for(db, connect, sleep=sleep) as hub,
            hub.subscribe("jobs") as jobs,
        ):
            await heard(jobs, "reconnect")
            await writer.execute("SELECT pg_terminate_backend(%s)", (opened[0].info.backend_pid,))
            while hub.listening:
                await asyncio.sleep(0.005)
            await writer.execute(*signal("jobs", db.name))  # nobody hears this
            assert not jobs._woken.is_set() and opened[0].closed
            go_on.set()
            assert await jobs.wait() == "reconnect"
            assert isinstance(hub.last_error, psycopg.OperationalError)
            await writer.execute(*signal("jobs", db.name))
            assert await jobs.wait() == "signal"
            assert len(opened) == 2

    run(work())


def test_without_a_server_it_tries_again_ever_more_slowly_and_polls(db):
    async def work():
        pauses, tries = [], []

        async def connect():
            tries.append(1)
            if len(tries) < 6:
                raise OSError("connection refused")
            return await db.connect_async()

        async def sleep(seconds):
            pauses.append(seconds)
            await asyncio.sleep(0.01)

        async with (
            hub_for(
                *(db, connect), sleep=sleep, poll_seconds=0.001, first_pause=1, longest_pause=5
            ) as hub,
            hub.subscribe("jobs") as jobs,
        ):
            assert await jobs.wait() == "start"
            assert await jobs.wait() == "poll"
            await heard(jobs, "reconnect")
            assert pauses == [1, 2, 4, 5, 5]
            assert hub.listening and str(hub.last_error) == "connection refused"

    run(work())


def test_a_server_that_does_not_answer_is_left(db):
    async def work():
        opened = []

        class Mute:
            """Accepts everything and never answers the question for a sign of life."""

            def __init__(self, real):
                self._real, self.closed = real, False

            def __getattr__(self, name):
                return getattr(self._real, name)

            async def execute(self, query):
                if query == "SELECT 1":
                    await asyncio.Event().wait()
                return await self._real.execute(query)

            async def close(self):
                self.closed = True
                await self._real.close()

        async def connect():
            real = await db.connect_async()
            opened.append(real if opened else Mute(real))
            return opened[-1]

        async with (
            hub_for(db, connect, check_seconds=0.02, answer_seconds=0.02) as hub,
            hub.subscribe("jobs") as jobs,
        ):
            await heard(jobs, "reconnect")
            await heard(jobs, "reconnect")
            assert opened[0].closed and len(opened) == 2 and hub.listening
            assert isinstance(hub.last_error, TimeoutError)

    run(work())


def test_signals_between_two_signs_of_life_are_not_lost(db):
    async def work():
        async with (
            await db.connect_async() as writer,
            hub_for(db, check_seconds=0.0005) as hub,
            hub.subscribe("jobs") as jobs,
        ):
            await heard(jobs, "reconnect")
            for _ in range(100):
                await writer.execute(*signal("jobs", db.name))
                assert await jobs.wait() == "signal"
            assert hub.last_error is None

    run(work())


def test_closing_ends_every_wait_and_leaves_nothing(db):
    async def work():
        hub = hub_for(db)
        async with hub, hub.subscribe("jobs") as jobs, hub.subscribe("mail") as mail:
            await heard(jobs, "reconnect")

            async def loop():
                return [reason async for reason in mail]

            looping = asyncio.create_task(loop())
            waiting = asyncio.create_task(jobs.wait())
            await asyncio.sleep(0)
            await hub.close()
            with pytest.raises(HubClosed):
                await waiting
            assert await looping == ["reconnect"]
            await hub.close()
        assert not hub.listening and hub._subscriptions == {}
        with pytest.raises(HubClosed):
            async with hub.subscribe("jobs"):
                pass
        with pytest.raises(RuntimeError, match="once"):
            await hub.__aenter__()

    run(work())


def test_closing_while_it_connects(db):
    async def work():
        async def connect():
            await asyncio.Event().wait()

        async with hub_for(db, connect), hub_for(db) as hub, hub.subscribe("x"):
            pass

    run(work())


def test_topics_are_only_texts(db):
    async def work():
        topics = ["", "it's; DROP", "ğ 漢字", "x" * 7999]
        async with await db.connect_async() as writer, hub_for(db) as hub:
            async with contexts(hub.subscribe(topic) for topic in topics) as subscriptions:
                for subscription in subscriptions:
                    await heard(subscription, "reconnect")
                    await writer.execute(*signal(subscription.topic, db.name))
                    assert await subscription.wait() == "signal"
            with pytest.raises(ValueError, match="7999"):
                async with hub.subscribe("ğ" * 4000):
                    pass

    run(work())


def test_bad_arguments():
    with pytest.raises(ValueError, match="7999"):
        signal("x" * 8000)
    for options in ({"poll_seconds": 0}, {"longest_pause": 0.01}, {"channel": "x" * 64}):
        with pytest.raises(ValueError):
            NotificationHub(None, **options)
