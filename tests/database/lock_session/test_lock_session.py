import asyncio
import secrets

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import LockSession, SessionLost  # noqa: E402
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
        return await asyncio.wait_for(work, 15)

    return run_async(limited())


def new_key():
    """Advisory locks are shared by the whole database, so every test takes keys of its own."""
    return secrets.randbits(63) - 2**62


async def value(connection, query, *parameters):
    return (await (await connection.execute(query, parameters)).fetchone())[0]


async def free(connection, key):
    """Whether another session gets the lock, by the plain function."""
    granted = await value(connection, "SELECT pg_try_advisory_lock(%s::bigint)", key)
    if granted:
        await connection.execute("SELECT pg_advisory_unlock(%s::bigint)", (key,))
    return granted


class Slow:
    """A connection whose answers can be held back after the server has given them."""

    def __init__(self, real):
        self._real = real
        self.answered = asyncio.Event()
        self.deliver = asyncio.Event()
        self.deliver.set()

    def __getattr__(self, name):
        return getattr(self._real, name)

    async def execute(self, query, parameters):
        cursor = await self._real.execute(query, parameters)
        self.answered.set()
        await self.deliver.wait()
        return cursor


def test_it_excludes_a_program_that_locks_the_usual_way(db):
    async def work():
        key, polls = new_key(), []
        other = await db.connect_async()

        async def sleep(seconds):
            polls.append(seconds)
            if len(polls) == 6:
                await other.execute("SELECT pg_advisory_unlock(%s::bigint)", (key,))

        async with (
            other,
            LockSession(db.connect_async, first_pause=1, longest_pause=9, sleep=sleep) as locks,
        ):
            async with locks.hold(key) as lock:
                assert not await free(other, key)
                assert lock.key == key and not lock.lost
            assert await free(other, key)

            await other.execute("SELECT pg_advisory_lock(%s::bigint)", (key,))
            async with locks.hold(key):
                assert polls == [1, 2, 4, 8, 9, 9]  # growing, then capped

    run(work())


def test_jobs_of_one_process_take_turns_in_order(db):
    async def work():
        key, order, inside = new_key(), [], 0

        async def job(number):
            nonlocal inside
            async with locks.hold(key):
                inside += 1
                assert inside == 1
                await asyncio.sleep(0)
                order.append(number)
                inside -= 1

        async with LockSession(db.connect_async) as locks:
            await asyncio.gather(*(job(number) for number in range(12)))
            assert order == list(range(12))
            assert locks._turns == {} and locks._held == {}

    run(work())


def test_many_locks_are_held_at_once_on_one_connection(db):
    async def work():
        keys = [new_key() for _ in range(15)]
        everybody = asyncio.Barrier(len(keys) + 1)

        async def job(key):
            async with locks.hold(key):
                await everybody.wait()
                await everybody.wait()

        async with LockSession(db.connect_async) as locks, await db.connect_async() as other:
            jobs = [asyncio.create_task(job(key)) for key in keys]
            await everybody.wait()
            assert db.sessions() == 2  # this one and the lock session
            assert not any([await free(other, key) for key in keys])
            await everybody.wait()
            await asyncio.gather(*jobs)
            assert all([await free(other, key) for key in keys])

    run(work())


def test_two_processes_never_hold_the_same_lock(db):
    async def work():
        key, inside, done = new_key(), 0, 0

        async def job(locks):
            nonlocal inside, done
            async with locks.hold(key):
                inside += 1
                assert inside == 1
                await asyncio.sleep(0.001)
                inside -= 1
                done += 1

        async with (
            LockSession(db.connect_async, first_pause=0.001, longest_pause=0.004) as one,
            LockSession(db.connect_async, first_pause=0.001, longest_pause=0.004) as two,
        ):
            await asyncio.gather(*(job(locks) for locks in (one, two) * 8))
        assert done == 16

    run(work())


def test_a_grant_that_arrives_after_the_cancel_is_given_back(db):
    async def work():
        key, slow = new_key(), None

        async def connect():
            nonlocal slow
            slow = Slow(await db.connect_async())
            return slow

        async def job():
            async with locks.hold(key):
                pytest.fail("the job was cancelled before it had the lock")

        async with LockSession(connect) as locks, await db.connect_async() as other:
            async with locks.hold(new_key()):  # opens the session
                pass
            slow.answered.clear()
            slow.deliver.clear()
            waiting = asyncio.create_task(job())
            await slow.answered.wait()
            assert not await free(other, key)  # granted, but the job does not know yet
            waiting.cancel()
            await asyncio.sleep(0)
            waiting.cancel()  # impatient callers cancel twice
            slow.deliver.set()
            with pytest.raises(asyncio.CancelledError):
                await waiting
            assert await free(other, key)
            assert locks._turns == {} and locks._held == {}
            async with locks.hold(key) as lock:  # on the same session: nothing was in doubt
                assert lock.session_pid == slow.info.backend_pid

    run(work())


def test_cancelling_a_job_that_waits_or_works_frees_everything(db):
    async def work():
        key, polled = new_key(), asyncio.Event()

        async def sleep(_):
            polled.set()
            await asyncio.Event().wait()

        async def job():
            async with locks.hold(key):
                started.set()
                await asyncio.Event().wait()

        async with (
            LockSession(db.connect_async, sleep=sleep) as locks,
            await db.connect_async() as other,
        ):
            await other.execute("SELECT pg_advisory_lock(%s::bigint)", (key,))
            started = asyncio.Event()
            polling, queued = asyncio.create_task(job()), asyncio.create_task(job())
            await polled.wait()
            for task in (queued, polling):
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            await other.execute("SELECT pg_advisory_unlock(%s::bigint)", (key,))

            working = asyncio.create_task(job())
            await started.wait()
            working.cancel()
            with pytest.raises(asyncio.CancelledError):
                await working
            assert await free(other, key)
            assert locks._turns == {}

    run(work())


def test_a_time_limit_around_the_wait_works(db):
    async def work():
        key = new_key()
        async with LockSession(db.connect_async) as locks, await db.connect_async() as other:
            await other.execute("SELECT pg_advisory_lock(%s::bigint)", (key,))
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.05), locks.hold(key):
                    pytest.fail("the other session has the lock")

    run(work())


def test_an_answer_that_never_comes_ends_the_session_and_all_its_locks(db):
    async def work():
        first, second, slow = new_key(), new_key(), None

        async def connect():
            nonlocal slow
            slow = Slow(await db.connect_async())
            return slow

        async with (
            LockSession(connect, answer_seconds=0.2) as locks,
            await db.connect_async() as other,
        ):
            with pytest.raises(SessionLost, match="before its job ended"):
                async with locks.hold(first) as lock:
                    slow.deliver.clear()
                    with pytest.raises(SessionLost):
                        async with locks.hold(second):
                            pytest.fail("no answer means no lock")
                    assert lock.lost
                    while not (await free(other, first) and await free(other, second)):
                        await asyncio.sleep(0.005)  # the server needs a moment to end a session

    run(work())


def test_a_session_that_is_cut_marks_every_lock_and_a_new_one_takes_over(db):
    async def work():
        async with LockSession(db.connect_async) as locks, await db.connect_async() as other:
            with pytest.raises(SessionLost, match="before its job ended"):
                async with locks.hold(new_key()) as one:
                    with pytest.raises(SessionLost):
                        async with locks.hold(new_key()) as two:
                            assert one.session_pid == two.session_pid
                            await value(
                                other, "SELECT pg_terminate_backend(%s, 5000)", one.session_pid
                            )
                            await locks.check()
                    assert one.lost and two.lost
            async with locks.hold(one.key) as again:
                assert again.session_pid != one.session_pid and not again.lost
                assert one.lost  # an old handle never becomes valid again

    run(work())


def test_the_jobs_own_error_is_the_one_that_is_seen(db):
    async def work():
        key = new_key()
        async with LockSession(db.connect_async) as locks, await db.connect_async() as other:
            with pytest.raises(KeyError):
                async with locks.hold(key):
                    raise KeyError("job")
            assert await free(other, key)
            with pytest.raises(KeyError):
                async with locks.hold(key) as lock:
                    await value(other, "SELECT pg_terminate_backend(%s, 5000)", lock.session_pid)
                    raise KeyError("job")
            assert lock.lost

    run(work())


def test_a_server_that_cannot_be_reached_is_an_error_and_not_a_lock():
    async def work():
        async def connect():
            raise psycopg.OperationalError("refused")

        locks = LockSession(connect)
        await locks.check()  # nothing is held, so there is nothing to lose
        with pytest.raises(SessionLost, match="refused"):
            async with locks.hold(1):
                pytest.fail("there is no session")
        assert locks._turns == {}

    run(work())


@pytest.mark.parametrize(
    "options",
    [{"first_pause": 0}, {"first_pause": 2, "longest_pause": 1}, {"answer_seconds": 0}],
)
def test_wrong_settings_are_refused(options):
    with pytest.raises(ValueError, match="must be positive"):
        LockSession(None, **options)


@pytest.mark.parametrize("key", [2**63, -(2**63) - 1])
def test_a_key_outside_64_bits_is_refused(key):
    async def work():
        with pytest.raises(ValueError, match="64 bit"):
            async with LockSession(None).hold(key):
                pytest.fail("the key does not fit")

    run(work())
