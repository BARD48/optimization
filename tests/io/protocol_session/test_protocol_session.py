import asyncio
import logging
import random
from functools import partial

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.io.protocol_session import (
    SessionKeeper,
    SessionNotKept,
    SessionUnknown,
    baseline,
    benchmark,
)

run = partial(run_virtual, strict=True)


class Server:
    """Knows its sessions and writes down what happens to them."""

    def __init__(self, trip=1.0):
        self.trip = trip
        self.sessions = {}
        self.events = []
        self.count = 0
        self.most = 0

    async def open(self, endpoint, identity):
        await asyncio.sleep(self.trip)
        self.count += 1
        session = (self.count, endpoint, identity)
        self.sessions[session] = 0  # calls that run in it
        self.most = max(self.most, len(self.sessions))
        self.events.append(("open", identity))
        return session

    async def close(self, session):
        assert self.sessions.pop(session) == 0, "closed while in use"
        self.events.append(("close", session[2]))
        await asyncio.sleep(self.trip)

    async def ask(self, session, seconds=1.0):
        if session not in self.sessions:
            await asyncio.sleep(self.trip)
            raise SessionUnknown(session)
        self.sessions[session] += 1
        try:
            await asyncio.sleep(seconds)
        finally:
            if session in self.sessions:
                self.sessions[session] -= 1
        return session

    def long(self, seconds):
        return partial(self.ask, seconds=seconds)

    @property
    def opened(self):
        return [identity for kind, identity in self.events if kind == "open"]


def test_concurrent_first_calls_open_one_session():
    async def main():
        server = Server()
        async with SessionKeeper(server.open, server.close) as keeper:
            calls = [keeper.call("e", "ann", server.ask) for _ in range(20)]
            first = await asyncio.gather(*calls)
            assert await keeper.call("e", "ann", server.ask) == first[0]
            assert set(first) == {(1, "e", "ann")} and server.opened == ["ann"]
        assert server.events == [("open", "ann"), ("close", "ann")]

    run(main())


def test_a_session_serves_one_identity_at_one_endpoint():
    async def main():
        server = Server()
        async with SessionKeeper(server.open, server.close) as keeper:
            keys = [("e", "ann"), ("e", "bob"), ("f", "ann"), ("ea", "nn"), ("e", "")] * 3
            answers = await asyncio.gather(*(keeper.call(*key, server.ask) for key in keys))
            assert [answer[1:] for answer in answers] == keys
            assert len(set(answers)) == 5 == server.count

    run(main())


def test_a_cancelled_first_caller_does_not_take_the_session_from_the_others():
    async def main():
        server = Server()
        async with SessionKeeper(server.open, server.close) as keeper:
            first, *others = [
                asyncio.create_task(keeper.call("e", "ann", server.ask)) for _ in range(4)
            ]
            await asyncio.sleep(0.5)
            first.cancel()
            assert len(set(await asyncio.gather(*others))) == 1
            assert first.cancelled() and server.count == 1

    run(main())


def test_an_exchange_without_callers_is_finished_and_used_later():
    async def main():
        server = Server()
        async with SessionKeeper(server.open, server.close) as keeper:
            only = asyncio.create_task(keeper.call("e", "ann", server.ask))
            await asyncio.sleep(0.5)
            only.cancel()
            await asyncio.sleep(5)
            assert server.count == 1
            await keeper.call("e", "ann", server.ask)
            assert server.count == 1
            again = asyncio.create_task(keeper.call("e", "bob", server.ask))
            await asyncio.sleep(0.5)
            again.cancel()
        assert server.sessions == {} and server.count == 2  # bob's was closed as well

    run(main())


def test_a_cancelled_request_leaves_the_session_to_the_others():
    async def main():
        server = Server()
        async with SessionKeeper(server.open, server.close, max_sessions=1) as keeper:
            slow = asyncio.create_task(keeper.call("e", "ann", server.long(100)))
            await asyncio.sleep(2)
            slow.cancel()
            assert (await keeper.call("e", "ann", server.ask))[0] == 1
            await keeper.call("e", "bob", server.ask)  # the place is free again

    run(main())


@pytest.mark.parametrize("cancelled", [False, True])
def test_a_failed_exchange_reaches_everybody_and_is_not_kept(cancelled):
    async def main():
        server, failures = Server(), [OSError("refused")]

        async def open(endpoint, identity):
            await asyncio.sleep(1)
            if failures:
                raise failures.pop()
            return await server.open(endpoint, identity)

        async with SessionKeeper(open, server.close, max_sessions=1) as keeper:
            calls = [asyncio.create_task(keeper.call("e", "ann", server.ask)) for _ in range(3)]
            await asyncio.sleep(0.5)
            if cancelled:  # nobody is left to look at the error; it must not be reported as lost
                for call in calls:
                    call.cancel()
            results = await asyncio.gather(*calls, return_exceptions=True)
            wanted = asyncio.CancelledError if cancelled else OSError
            assert [type(result) for result in results] == [wanted] * 3
            await asyncio.sleep(2)
            assert (await keeper.call("e", "bob", server.ask))[2] == "bob"
            assert (await keeper.call("e", "ann", server.ask))[2] == "ann"

    run(main())


def test_forgotten_sessions_are_opened_again_once_for_all_calls():
    async def main():
        server = Server()
        async with SessionKeeper(server.open, server.close) as keeper:
            old = await keeper.call("e", "ann", server.ask)
            server.sessions.clear()
            answers = await asyncio.gather(
                *(keeper.call("e", "ann", server.ask) for _ in range(10))
            )
            assert set(answers) == {(2, "e", "ann")} and old not in answers
            assert server.opened == ["ann"] * 2
        assert server.events[-1] == ("close", "ann") and server.sessions == {}

    run(main())


def test_a_late_refusal_does_not_drop_the_new_session():
    async def main():
        server = Server()

        async def refused_late(session):
            if session[0] == 1:
                await asyncio.sleep(50)
                raise SessionUnknown
            return session

        async with SessionKeeper(server.open, server.close) as keeper:
            late = asyncio.create_task(keeper.call("e", "ann", refused_late))
            await asyncio.sleep(2)
            server.sessions.clear()
            assert (await keeper.call("e", "ann", server.ask))[0] == 2
            assert (await late)[0] == 2 and server.count == 2
            assert (await keeper.call("e", "ann", server.ask))[0] == 2

    run(main())


def test_a_second_refusal_ends_it():
    async def main():
        server, sent = Server(), []

        async def refused(session):
            sent.append(session[0])
            raise SessionUnknown("no such session")

        async with SessionKeeper(server.open, server.close) as keeper:
            with pytest.raises(SessionNotKept) as caught:
                await keeper.call("e", "ann", refused)
            assert isinstance(caught.value.__cause__, SessionUnknown)
            assert sent == [1, 2] == list(range(1, server.count + 1))
            assert (await keeper.call("e", "ann", server.ask))[0] == 3
            server.sessions.clear()

    # the sessions 1 and 2 are not closed: as far as the client knows, they do not exist
    run(main())


def test_other_errors_are_not_repeated_and_keep_the_session():
    async def main():
        server, sent = Server(), []

        async def broken(session):
            sent.append(session)
            raise ConnectionResetError("the connection broke, and who knows what was done")

        async with SessionKeeper(server.open, server.close) as keeper:
            for _ in range(2):
                with pytest.raises(ConnectionResetError):
                    await keeper.call("e", "ann", broken)
            assert len(sent) == 2 and server.count == 1

    run(main())


def test_trouble_of_an_inner_keeper_does_not_repeat_the_outer_call():
    async def main():
        server, sent = Server(), []

        async def refused(session):
            raise SessionUnknown

        async with (
            SessionKeeper(server.open, server.close) as inner,
            SessionKeeper(server.open, server.close) as outer,
        ):

            async def pay(session):
                sent.append(session)
                return await inner.call("bank", "ann", refused)

            with pytest.raises(SessionNotKept):
                await outer.call("e", "ann", pay)
            assert len(sent) == 1

    run(main())


def test_the_session_unused_for_longest_makes_room():
    async def main():
        server = Server()
        async with SessionKeeper(server.open, server.close, max_sessions=2) as keeper:
            for who in ("ann", "bob", "ann", "cid", "ann", "bob"):
                await keeper.call("e", who, server.ask)
            assert server.events == [
                ("open", "ann"),
                ("open", "bob"),
                ("close", "bob"),
                ("open", "cid"),
                ("close", "cid"),
                ("open", "bob"),
            ]

    run(main())


def test_a_call_waits_while_all_sessions_are_in_use():
    async def main():
        server = Server()
        clock = asyncio.get_running_loop().time
        async with SessionKeeper(server.open, server.close, max_sessions=2) as keeper:
            begin = clock()
            busy = [
                asyncio.create_task(keeper.call("e", who, server.long(seconds)))
                for who, seconds in (("ann", 30), ("bob", 10))
            ]
            await asyncio.sleep(2)
            impatient = asyncio.create_task(keeper.call("e", "dan", server.ask))
            waiting = [asyncio.create_task(keeper.call("e", "cid", server.ask)) for _ in range(3)]
            await asyncio.sleep(2)
            impatient.cancel()
            assert {answer[2] for answer in await asyncio.gather(*waiting)} == {"cid"}
            assert clock() - begin == pytest.approx(1 + 10 + 1 + 1 + 1)  # close, open, ask
            await asyncio.gather(*busy)
            assert server.opened == ["ann", "bob", "cid"] and server.most == 2

    run(main())


def test_the_limit_holds_under_random_load():
    async def main(seed):
        pick, server = random.Random(seed), Server()

        async def user():
            for _ in range(15):
                who = f"user {pick.randrange(9)}"
                call = keeper.call("e", who, server.long(pick.random() * 4))
                try:
                    answer = await asyncio.wait_for(call, pick.choice([3, 50, 500]))
                    assert answer[2] == who
                except TimeoutError:
                    pass
                await asyncio.sleep(pick.random() * 3)
                if pick.random() < 0.05:
                    server.sessions = {s: users for s, users in server.sessions.items() if users}

        async def close(session):
            if session in server.sessions:
                await server.close(session)

        async with SessionKeeper(server.open, close, max_sessions=4) as keeper:
            await asyncio.gather(*(user() for _ in range(8)))
        assert server.sessions == {} and server.most == 4

    for seed in range(5):
        run(main(seed))


def test_an_error_while_closing_is_logged_and_hinders_nobody(caplog):
    async def main():
        server = Server()

        async def close(session):
            raise OSError("no route")

        async with SessionKeeper(server.open, close, max_sessions=1) as keeper:
            assert (await keeper.call("e", "ann", server.ask))[2] == "ann"
            assert (await keeper.call("e", "bob", server.ask))[2] == "bob"

    with caplog.at_level(logging.WARNING):
        run(main())
    assert [record.message for record in caplog.records] == ["a session could not be closed"] * 2


def test_closing_waits_for_running_calls_and_refuses_new_ones():
    async def main():
        server = Server()
        keeper = SessionKeeper(server.open, server.close, max_sessions=1)
        running = asyncio.create_task(keeper.call("e", "ann", server.long(20)))
        waiting = asyncio.create_task(keeper.call("e", "bob", server.ask))
        await asyncio.sleep(5)
        closing = asyncio.create_task(keeper.aclose())
        await asyncio.sleep(1)
        assert not closing.done() and not running.done()
        for refused in (waiting, keeper.call("e", "ann", server.ask)):
            with pytest.raises(RuntimeError, match="closed"):
                await refused
        assert (await running)[2] == "ann"
        await closing
        assert server.events == [("open", "ann"), ("close", "ann")]
        await keeper.aclose()

    run(main())


def test_a_keeper_that_was_not_used_can_be_closed_and_the_limit_is_checked():
    async def main():
        async with SessionKeeper(Server().open, Server().close):
            await asyncio.sleep(0)

    run(main())
    with pytest.raises(ValueError, match="max_sessions"):
        SessionKeeper(Server().open, Server().close, max_sessions=0)


def test_the_baseline_closes_its_session_after_an_error():
    async def main():
        server = Server()

        async def broken(session):
            raise KeyError

        assert (await baseline.call_once(server.open, server.close, "e", "ann", server.ask))[0] == 1
        with pytest.raises(KeyError):
            await baseline.call_once(server.open, server.close, "e", "ann", broken)
        assert server.sessions == {} and server.count == 2

    run(main())


def test_the_benchmark_gives_equal_answers_with_fewer_exchanges():
    plan = benchmark.make(12, 15)
    alone, kept = (variant.run(plan) for variant in benchmark.SUITE.variants)
    assert alone.answers == kept.answers
    questions = sum(step.questions for steps in plan for step in steps)
    assert alone.server.handshakes == questions > 2 * kept.server.handshakes
    assert alone.server.refusals == 0 < kept.server.refusals
    assert kept.server.most_open <= 9
    assert all(answer.endswith(f"for user {user} at service")
               for user, answers in enumerate(kept.answers) for answer in answers)  # fmt: skip
