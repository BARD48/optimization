import asyncio
import sys

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.cancel_on_disconnect import (
    ClientChannel,
    ClientGone,
    baseline,
    run_while_connected,
)

GOODBYE = {"type": "http.disconnect"}


def run(main):
    return run_virtual(main, strict=True)


class Server:
    """Delivers messages at given times, as an ASGI server does through ``receive``."""

    def __init__(self, *timed):
        self.timed = list(timed)
        self.readers = self.most_readers = self.reads = 0

    async def receive(self):
        self.readers += 1
        self.reads += 1
        self.most_readers = max(self.most_readers, self.readers)
        try:
            if not self.timed:
                await asyncio.Event().wait()
            at, message = self.timed[0]
            if (left := at + 1000 - asyncio.get_running_loop().time()) > 0:
                await asyncio.sleep(left)
            self.timed.pop(0)
            if isinstance(message, Exception):
                raise message
            return message
        finally:
            self.readers -= 1


class Work:
    def __init__(self, seconds, *, result="answer", cleanup=0.0, fails=None):
        self.seconds, self.result, self.cleanup, self.fails = seconds, result, cleanup, fails
        self.events = []

    async def __call__(self):
        self.events.append("began")
        try:
            await asyncio.sleep(self.seconds)
        except asyncio.CancelledError:
            self.events.append(f"cancelled {asyncio.current_task().cancelling()}")
            await asyncio.sleep(self.cleanup)
            self.events.append("cleaned up")
            if self.fails:
                raise self.fails from None
            raise
        self.events.append("finished")
        if self.fails:
            raise self.fails
        return self.result


def test_the_result_is_unchanged_while_the_client_stays():
    async def main():
        server, result = Server(), object()
        client = ClientChannel(server.receive)
        for _ in range(3):
            assert await run_while_connected(client, Work(5, result=result)) is result
        assert server.readers == 0 and server.most_readers == 1

    run(main())


def test_an_error_of_the_work_is_unchanged_too():
    async def main():
        error = KeyError("missing")
        with pytest.raises(KeyError) as caught:
            await run_while_connected(ClientChannel(Server().receive), Work(1, fails=error))
        assert caught.value is error and caught.value.__cause__ is None

    run(main())


def test_the_work_is_cancelled_once_and_awaited():
    async def main():
        loop, work = asyncio.get_running_loop(), Work(100, cleanup=2)
        client = ClientChannel(Server((3, GOODBYE)).receive)
        with pytest.raises(ClientGone) as caught:
            await run_while_connected(client, work)
        assert loop.time() == pytest.approx(1005)
        assert work.events == ["began", "cancelled 1", "cleaned up"]
        assert client.left and caught.value.__cause__ is None

    run(main())


@pytest.mark.parametrize("leaves", [0, 0.5, 0.95, 1.05, 2])
def test_whoever_is_first_decides(leaves):
    async def main():
        client = ClientChannel(Server((leaves, GOODBYE)).receive)
        if leaves > 1:
            assert await run_while_connected(client, Work(1)) == "answer"
        else:
            with pytest.raises(ClientGone):
                await run_while_connected(client, Work(1))

    run(main())


def test_nothing_is_started_for_a_client_that_is_known_to_have_left():
    async def main():
        client, work = ClientChannel(Server((0, GOODBYE)).receive), Work(1)
        await client.gone()
        for must_finish in (False, True):
            with pytest.raises(ClientGone, match="before the work began"):
                await run_while_connected(client, work, must_finish=must_finish)
        assert work.events == []

    run(main())


def test_work_with_effects_finishes_and_its_answer_is_dropped():
    async def main():
        loop, work = asyncio.get_running_loop(), Work(5)
        with pytest.raises(ClientGone):
            await run_while_connected(
                ClientChannel(Server((1, GOODBYE)).receive), work, must_finish=True
            )
        assert work.events == ["began", "finished"] and loop.time() == pytest.approx(1005)

    run(main())


def test_nobody_misses_that_work_with_effects_failed():
    async def main():
        with pytest.raises(OSError, match="not saved"):
            await run_while_connected(
                ClientChannel(Server((1, GOODBYE)).receive),
                Work(5, fails=OSError("not saved")),
                must_finish=True,
            )

    run(main())


def test_a_failed_cleanup_is_the_cause():
    async def main():
        error = OSError("cleanup")
        with pytest.raises(ClientGone) as caught:
            await run_while_connected(
                ClientChannel(Server((1, GOODBYE)).receive), Work(5, fails=error)
            )
        assert caught.value.__cause__ is error

    run(main())


def test_the_body_is_read_first_and_an_unexpected_message_is_kept():
    async def main():
        extra = {"type": "http.request", "body": b"late", "more_body": False}
        server = Server((0, {"type": "http.request", "body": b"all"}), (1, extra), (9, GOODBYE))
        client = ClientChannel(server.receive)
        assert (await client())["body"] == b"all"
        assert await run_while_connected(client, Work(3)) == "answer"
        assert await client() is extra
        assert await client() is GOODBYE and await client() is GOODBYE
        assert server.reads == 4  # one of them was given up when the work was done

    run(main())


def test_a_body_that_nobody_reads_does_not_fill_the_memory():
    async def main():
        chunks = [(0, {"type": "http.request", "body": bytes([n])}) for n in range(50)]
        server = Server(*chunks, (0, GOODBYE))
        client = ClientChannel(server.receive, most_kept=4)
        assert await run_while_connected(client, Work(3)) == "answer"
        assert server.reads == 4
        assert [(await client())["body"][0] for _ in range(50)] == list(range(50))
        await client.gone()

    run(main())


def test_there_is_one_reader_at_a_time():
    async def main():
        server = Server((5, GOODBYE))
        client = ClientChannel(server.receive)

        async def curious():
            await asyncio.sleep(1)
            return await client()

        with pytest.raises(RuntimeError, match="another task"):
            await run_while_connected(client, curious)
        assert server.most_readers == 1

    run(main())


@pytest.mark.parametrize("must_finish", [False, True])
def test_a_failing_channel_ends_the_work_and_is_reported(must_finish):
    async def main():
        work = Work(5)
        client = ClientChannel(Server((1, OSError("reset"))).receive)
        with pytest.raises(OSError, match="reset"):
            await run_while_connected(client, work, must_finish=must_finish)
        assert work.events[-1] == ("finished" if must_finish else "cleaned up")

    run(main())


@pytest.mark.parametrize("must_finish", [False, True])
@pytest.mark.parametrize("again", [False, True])
def test_a_cancelled_caller_takes_the_work_along(must_finish, again):
    async def main():
        server, work = Server((9, GOODBYE)), Work(5, cleanup=2)
        call = asyncio.create_task(
            run_while_connected(ClientChannel(server.receive), work, must_finish=must_finish)
        )
        await asyncio.sleep(1)
        call.cancel()
        if again:
            await asyncio.sleep(1)
            call.cancel()
        with pytest.raises(asyncio.CancelledError):
            await call
        assert work.events == ["began", "cancelled 1", "cleaned up"] and server.readers == 0

    run(main())


@pytest.mark.parametrize("way", [baseline.run_to_the_end, baseline.run_and_ask])
def test_the_usual_ways_give_the_same_answer(way):
    async def main():
        assert await way(ClientChannel(Server().receive), Work(3.5)) == "answer"

    run(main())


def test_asking_now_and_then_notices_late():
    async def main():
        work = Work(5)
        with pytest.raises(ClientGone):
            await baseline.run_and_ask(ClientChannel(Server((1.2, GOODBYE)).receive), work)
        assert asyncio.get_running_loop().time() == pytest.approx(1002)

    run(main())


@pytest.mark.skipif(sys.version_info < (3, 12), reason="eager tasks came with Python 3.12")
def test_work_that_ends_without_waiting():
    async def main():
        asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)

        async def at_once():
            return 7

        assert await run_while_connected(ClientChannel(Server().receive), at_once) == 7

    run(main())


def test_a_wrong_bound_is_refused():
    with pytest.raises(ValueError, match="most_kept"):
        ClientChannel(Server().receive, most_kept=0)
