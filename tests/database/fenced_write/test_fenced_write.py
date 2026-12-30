import asyncio
import secrets

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import LockLost, fenced  # noqa: E402
from velopt.database._postgres import run_async, scratch, unavailable  # noqa: E402
from velopt.database.fenced_write import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch() as place:
        with place.connect() as connection:
            connection.execute("CREATE TABLE log (place serial PRIMARY KEY, author text)")
        yield place
        assert place.none_left()


def run(work):
    async def limited():
        return await asyncio.wait_for(work, 15)

    return run_async(limited())


def new_key():
    return secrets.randbits(63) - 2**62


async def lock(connection, key):
    await connection.execute("SELECT pg_advisory_lock(%s::bigint)", (key,))
    return connection.info.backend_pid


async def cut(connection, pid):
    await connection.execute("SELECT pg_terminate_backend(%s, 5000)", (pid,))


async def authors(connection):
    rows = await (await connection.execute("SELECT author FROM log ORDER BY place")).fetchall()
    return [author for (author,) in rows]


async def write(connection, author):
    await connection.execute("INSERT INTO log (author) VALUES (%s)", (author,))


def test_a_held_lock_lets_the_write_through_for_every_kind_of_key(db):
    async def work():
        async with await db.connect_async() as holder, await db.connect_async() as writer:
            pid = holder.info.backend_pid
            for key in (0, 1, -1, 2**63 - 1, -(2**63), 2**31, 2**32, -(2**31) - 1):
                await lock(holder, key)
                async with fenced(writer, key, pid) as connection:
                    await write(connection, str(key))
                assert (await authors(writer))[-1] == str(key)
                with pytest.raises(LockLost):  # the neighbour is another lock
                    async with fenced(writer, key ^ 1, pid):
                        pytest.fail("this key is not locked")
                await holder.execute("SELECT pg_advisory_unlock(%s::bigint)", (key,))
                with pytest.raises(LockLost):
                    async with fenced(writer, key, pid):
                        pytest.fail("the lock was given back")
            assert len(await authors(writer)) == 8

    run(work())


def test_a_session_that_was_cut_writes_nothing_and_takes_nothing(db):
    async def work():
        key = new_key()
        async with (
            await db.connect_async() as holder,
            await db.connect_async() as writer,
            await db.connect_async() as other,
        ):
            pid = await lock(holder, key)
            await cut(other, pid)
            with pytest.raises(LockLost, match=str(pid)):
                async with fenced(writer, key, pid):
                    await write(writer, "late")
            # The usual way does write, which is the problem.
            async with baseline.assumed(writer, key, pid):
                await write(writer, "unnoticed")
            assert await authors(writer) == ["unnoticed"]
            granted = await other.execute("SELECT pg_try_advisory_lock(%s::bigint)", (key,))
            assert (await granted.fetchone())[0]  # nobody took it again behind our back

    run(work())


def test_a_lock_that_another_session_holds_does_not_count(db):
    async def work():
        key = new_key()
        async with (
            await db.connect_async() as first,
            await db.connect_async() as second,
            await db.connect_async() as writer,
        ):
            pid = await lock(first, key)
            await cut(writer, pid)
            successor = await lock(second, key)
            with pytest.raises(LockLost):
                async with fenced(writer, key, pid):
                    await write(writer, "late")
            async with fenced(writer, key, successor):
                await write(writer, "successor")
            assert await authors(writer) == ["successor"]

    run(work())


def test_a_shared_lock_does_not_count(db):
    async def work():
        key = new_key()
        async with await db.connect_async() as holder, await db.connect_async() as writer:
            await holder.execute("SELECT pg_advisory_lock_shared(%s::bigint)", (key,))
            with pytest.raises(LockLost):
                async with fenced(writer, key, holder.info.backend_pid):
                    pytest.fail("others may share this lock")

    run(work())


def test_the_next_holder_waits_until_a_write_that_was_checked_is_committed(db):
    async def work():
        key = new_key()
        async with (
            await db.connect_async() as first,
            await db.connect_async() as second,
            await db.connect_async() as old,
            await db.connect_async() as new,
            await db.connect_async() as watch,
        ):
            pid = await lock(first, key)

            async def successor():
                async with fenced(new, key, second.info.backend_pid):
                    seen = await authors(new)
                    await write(new, "new")
                    return seen

            async with fenced(old, key, pid):
                await cut(watch, pid)  # after the check, before the commit
                await lock(second, key)
                following = asyncio.create_task(successor())
                while True:
                    waiting = await watch.execute(
                        "SELECT wait_event_type = 'Lock' FROM pg_stat_activity WHERE pid = %s",
                        (new.info.backend_pid,),
                    )
                    if (await waiting.fetchone())[0]:
                        break
                    await asyncio.sleep(0.005)
                await write(old, "old")
                assert not following.done()
            assert await following == ["old"]
            with pytest.raises(LockLost):
                async with fenced(old, key, pid):
                    await write(old, "too late")
            assert await authors(watch) == ["old", "new"]

    run(work())


@pytest.mark.parametrize("error", [KeyError, asyncio.CancelledError])
def test_a_block_that_fails_writes_nothing_and_frees_its_turn(db, error):
    async def work():
        key = new_key()
        async with await db.connect_async() as holder, await db.connect_async() as writer:
            pid = await lock(holder, key)
            with pytest.raises(error):
                async with fenced(writer, key, pid):
                    await write(writer, "half")
                    raise error()
            async with fenced(writer, key, pid):
                assert await authors(writer) == []

    run(work())


def test_it_refuses_to_cover_a_transaction_that_has_begun(db):
    async def work():
        async with await db.connect_async() as writer:
            async with writer.transaction():
                with pytest.raises(ValueError, match="its own transaction"):
                    async with fenced(writer, 1, 1):
                        pytest.fail("earlier writes would not be covered")
            with pytest.raises(ValueError, match="64 bit"):
                async with fenced(writer, 2**63, 1):
                    pytest.fail("the key does not fit")

    run(work())
