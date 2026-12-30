import asyncio
import http.client
import random
import socket
from collections import Counter

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.stand_in_service import ServiceCounts, StandInService
from velopt.measurement.stand_in_service.baseline import FixedReply


def run(work):
    """On a real loop, with a limit on the time it may hang."""

    async def limited():
        async with asyncio.timeout(20):
            return await work()

    return asyncio.run(limited())


def exchange(address, *requests):
    """Several requests on one connection: (method, body, headers) -> (status, body, headers)."""
    connection = http.client.HTTPConnection(address.removeprefix("http://"), timeout=10)
    try:
        replies = []
        for method, body, headers in requests:
            connection.request(method, "/any/path", body, headers)
            response = connection.getresponse()
            replies.append((response.status, response.read(), response.headers))
        return replies
    finally:
        connection.close()


def raw(address, data):
    host, port = address.removeprefix("http://").split(":")
    with socket.create_connection((host, int(port)), timeout=10) as connection:
        connection.sendall(data)
        received = b""
        while block := connection.recv(65536):
            received += block
    return received


# limits ----------------------------------------------------------------------------------------


def test_the_concurrency_limit_is_exact():
    async def work():
        clock = asyncio.get_running_loop().time
        begin = clock()
        service = StandInService(bytes.upper, latency=1, concurrency=3, clock=clock)
        first = await asyncio.gather(*(service.handle(b"a") for _ in range(5)))
        second = await asyncio.gather(*(service.handle(b"a") for _ in range(3)))
        return first, second, service.counts, clock() - begin

    first, second, counts, now = run_virtual(work(), strict=True)
    assert [reply.status for reply in first] == [200, 200, 200, 503, 503]
    assert [reply.body for reply in second] == [b"A"] * 3
    assert now == 2
    assert counts == ServiceCounts(received=8, answered=6, over_concurrency=2, most_at_once=3)


@pytest.mark.parametrize("seed", range(20))
def test_the_window_equals_a_plain_count(seed):
    rng = random.Random(seed)
    limit, window = rng.randint(1, 6), rng.choice([1.0, 5.0, 7.5])
    arrivals, at = [], 0.0
    for _ in range(300):
        at += rng.choice([0, 0, 0.25, 0.5, 1, 2.5])
        arrivals.append(at)
    now = [0.0]

    async def at_once(seconds):
        return None

    async def work():
        service = StandInService(
            bytes, per_window=limit, window=window, clock=lambda: now[0], sleep=at_once
        )
        replies = []
        for now[0] in arrivals:
            replies.append(await service.handle(b""))
        return replies

    accepted = []
    for at, reply in zip(arrivals, asyncio.run(work()), strict=True):
        recent = [time for time in accepted if at - time < window]
        if len(recent) < limit:
            assert reply.status == 200
            accepted.append(at)
        else:
            assert reply.status == 429
            wait = reply.retry_after
            assert wait >= 1 and at + wait >= recent[-limit] + window
            assert wait == 1 or at + wait - 1 < recent[-limit] + window


def test_waiting_as_told_is_enough():
    async def work():
        clock = asyncio.get_running_loop().time
        service = StandInService(bytes, latency=0, per_window=2, window=7.5, clock=clock)
        statuses = []
        for _ in range(3):
            reply = await service.handle(b"")
            statuses.append(reply.status)
        await asyncio.sleep(reply.retry_after)
        return statuses, (await service.handle(b"")).status, service.counts

    statuses, after, counts = run_virtual(work(), strict=True)
    assert statuses == [200, 200, 429] and after == 200
    assert counts.over_rate == 1 and counts.answered == 3


def test_a_request_refused_for_concurrency_takes_no_place_in_the_window():
    async def work():
        clock = asyncio.get_running_loop().time
        service = StandInService(
            bytes, latency=1, concurrency=1, per_window=2, window=100, clock=clock
        )
        await asyncio.gather(service.handle(b""), service.handle(b""))
        return (await service.handle(b"")).status, (await service.handle(b"")).status

    assert run_virtual(work(), strict=True) == (200, 429)


# time and failures -----------------------------------------------------------------------------


def test_the_latency_is_kept_and_may_be_drawn():
    async def work():
        clock = asyncio.get_running_loop().time
        times = []
        for latency in (0.25, lambda chance: chance.choice([1.0, 2.0])):
            service = StandInService(bytes, latency=latency, clock=clock)
            for _ in range(20):
                start = clock()
                await service.handle(b"")
                times.append(round(clock() - start, 9))
        return times

    times = run_virtual(work(), strict=True)
    assert set(times[:20]) == {0.25} and set(times[20:]) == {1.0, 2.0}


def fates(seed, *, at_once):
    async def work():
        clock = asyncio.get_running_loop().time
        service = StandInService(
            bytes,
            latency=lambda chance: chance.random(),
            failure_rate=0.3,
            seed=seed,
            clock=clock,
        )
        replies = []
        for _ in range(0, 200, at_once):
            replies += await asyncio.gather(*(service.handle(b"") for _ in range(at_once)))
        assert service.counts.failed + service.counts.answered == 200
        return [reply.status for reply in replies]

    return run_virtual(work(), strict=True)


def test_the_fate_of_a_request_follows_from_seed_and_number():
    alone = fates(1, at_once=1)
    assert fates(1, at_once=1) == fates(1, at_once=20) == alone
    assert fates(2, at_once=1) != alone
    assert 30 < Counter(alone)[500] < 90


@pytest.mark.parametrize(("rate", "status"), [(0, 200), (1, 500)])
def test_never_and_always_failing(rate, status):
    async def work():
        clock = asyncio.get_running_loop().time
        service = StandInService(bytes, failure_rate=rate, clock=clock)
        return {(await service.handle(b"")).status for _ in range(100)}

    assert run_virtual(work(), strict=True) == {status}


def test_a_cancelled_request_frees_its_place():
    async def work():
        clock = asyncio.get_running_loop().time
        service = StandInService(bytes, latency=5, concurrency=1, clock=clock)
        waiting = asyncio.create_task(service.handle(b""))
        await asyncio.sleep(1)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        return (await service.handle(b"")).status, service.counts

    status, counts = run_virtual(work(), strict=True)
    assert status == 200 and counts.cancelled == 1 and counts.answered == 1


def broken(body):
    raise ZeroDivisionError


def test_an_error_in_the_answer_is_not_hidden_and_frees_the_place():
    async def work():
        clock = asyncio.get_running_loop().time
        service = StandInService(broken, concurrency=1, clock=clock)
        for _ in range(2):
            with pytest.raises(ZeroDivisionError):
                await service.handle(b"")
        return service.counts

    assert run_virtual(work(), strict=True) == ServiceCounts(received=2, most_at_once=1)


def test_an_error_in_the_answer_ends_the_connection_only():
    async def work():
        async with StandInService(broken, latency=0) as service:
            address = await service.start()
            request = b"GET / HTTP/1.1\r\n\r\n"
            return [await asyncio.to_thread(raw, address, request) for _ in range(2)]

    assert run(work) == [b"", b""]


# HTTP ------------------------------------------------------------------------------------------


def test_http_replies_on_a_kept_connection():
    async def work():
        async with StandInService(bytes.upper, latency=0, per_window=2) as service:
            address = await service.start()
            plain = ("POST", b"abc", {})
            replies = await asyncio.to_thread(exchange, address, plain, ("GET", None, {}), plain)
        return replies, service.counts

    replies, counts = run(work)
    assert [(status, body) for status, body, _ in replies[:2]] == [(200, b"ABC"), (200, b"")]
    status, _, headers = replies[2]
    assert status == 429 and 1 <= int(headers["Retry-After"]) <= 60
    assert counts.received == 3


def test_http_close_continue_and_old_clients():
    async def work():
        async with StandInService(bytes.upper, latency=0) as service:
            address = await service.start()
            return [
                await asyncio.to_thread(raw, address, data)
                for data in (
                    b"POST / HTTP/1.1\r\nConnection: close\r\nContent-Length: 2\r\n\r\nab",
                    b"POST / HTTP/1.0\r\nContent-Length: 2\r\n\r\nab",
                    b"POST / HTTP/1.1\r\nExpect: 100-continue\r\nConnection: close\r\n"
                    b"Content-Length: 2\r\n\r\nab",
                )
            ]

    closed, old, waited = run(work)
    assert closed.startswith(b"HTTP/1.1 200 OK\r\n") and closed.endswith(b"\r\n\r\nAB")
    assert old.endswith(b"\r\n\r\nAB")
    assert waited.startswith(b"HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 200 OK\r\n")


@pytest.mark.parametrize(
    ("data", "status"),
    [
        (b"POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n", 411),
        (b"POST / HTTP/1.1\r\nContent-Length: 11\r\n\r\n", 413),
        (b"POST / HTTP/1.1\r\nContent-Length: -1\r\n\r\n", 400),
        (b"POST / HTTP/1.1\r\nContent-Length: ten\r\n\r\n", 400),
        (b"nonsense\r\n\r\n", 400),
        (b"GET / HTTP/1.1\r\nX: " + b"x" * 70_000 + b"\r\n\r\n", 431),
    ],
)
def test_bad_requests_are_refused_and_do_not_reach_the_service(data, status):
    async def work():
        async with StandInService(bytes, latency=0, max_body=10) as service:
            received = await asyncio.to_thread(raw, await service.start(), data)
            return received, service.counts.received

    received, count = run(work)
    assert received.startswith(b"HTTP/1.1 %d " % status) and count == 0


def test_a_client_that_leaves_early_does_no_harm():
    async def work():
        async with StandInService(bytes.upper, latency=0) as service:
            address = await service.start()
            host, port = address.removeprefix("http://").split(":")
            for data in (b"", b"POST / HT", b"POST / HTTP/1.1\r\nContent-Length: 5\r\n\r\nab"):
                _, writer = await asyncio.open_connection(host, int(port))
                writer.write(data)
                await writer.drain()
                writer.close()
                await writer.wait_closed()
            return await asyncio.to_thread(exchange, address, ("POST", b"x", {}))

    assert run(work)[0][:2] == (200, b"X")


def test_closing_ends_idle_and_waiting_connections_and_frees_the_port():
    async def work():
        logged = []
        asyncio.get_running_loop().set_exception_handler(lambda _, about: logged.append(about))
        service = StandInService(bytes, latency=3600)
        address = await service.start()
        host, port = address.removeprefix("http://").split(":")
        idle_reader, idle_writer = await asyncio.open_connection(host, int(port))
        reader, writer = await asyncio.open_connection(host, int(port))
        writer.write(b"POST / HTTP/1.1\r\nContent-Length: 0\r\n\r\n")
        while service.counts.received == 0:
            await asyncio.sleep(0)
        await service.aclose()
        await service.aclose()
        assert await idle_reader.read() == b"" and await reader.read() == b""
        for open_writer in (idle_writer, writer):
            open_writer.close()
        assert service.counts.cancelled == 1 and not service._connections
        assert asyncio.all_tasks() == {asyncio.current_task()}
        assert await service.start(int(port)) == address
        await service.aclose()
        assert logged == []  # closing is not an error

    run(work)


def test_it_listens_only_once():
    async def work():
        async with StandInService(bytes) as service:
            await service.start()
            with pytest.raises(RuntimeError, match="already"):
                await service.start()

    run(work)


# arguments and baseline ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "wrong",
    [
        {"concurrency": 0},
        {"per_window": 0},
        {"window": 0},
        {"latency": -1},
        {"failure_rate": 1.1},
        {"failure_rate": -0.1},
        {"max_body": -1},
    ],
)
def test_wrong_options_are_refused(wrong):
    with pytest.raises(ValueError):
        StandInService(bytes, **wrong)


def test_the_mock_never_refuses():
    async def work():
        mock = FixedReply(b"yes")
        return await asyncio.gather(*(mock.handle(b"") for _ in range(100)))

    assert {reply.status for reply in asyncio.run(work())} == {200}
