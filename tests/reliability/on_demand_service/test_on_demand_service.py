import asyncio
import subprocess
import sys

import pytest

from velopt.reliability.on_demand_service import OnDemandService, ServiceUnavailable, optimized
from velopt.reliability.on_demand_service.benchmark import SUITE
from velopt.reliability.on_demand_service.example import request, server_command

DEAF = [sys.executable, "-I", "-S", "-c", "import time; time.sleep(20)"]


async def at_once(port):
    return True


def quick_service(**options):
    """A service that does nothing and is ready immediately, where no answer is needed."""
    return OnDemandService(lambda port: DEAF, ready=at_once, **options)


@pytest.fixture(autouse=True)
def children(monkeypatch):
    """Every process that is started, so that a test can prove that none is left."""
    started, popen = [], subprocess.Popen

    def start(*arguments, **options):
        started.append(popen(*arguments, **options))
        return started[-1]

    monkeypatch.setattr(optimized.subprocess, "Popen", start)
    yield started
    left = [process for process in started if process.poll() is None]
    for process in left:
        process.kill()
        process.wait()
    assert left == []


def run(test):
    asyncio.run(asyncio.wait_for(test, 10))


async def until(condition):
    while not condition():
        await asyncio.sleep(0.005)


def test_the_first_requests_start_one_service_and_the_next_ones_use_it(children):
    async def test():
        async with OnDemandService(server_command) as service:
            port = await service.listen()
            assert not service.running and children == []
            answers = await asyncio.gather(*(request(port, f"/{n}") for n in range(8)))
            assert answers == [(200, f"/{n}".encode()) for n in range(8)]
            assert await request(port, "/more") == (200, b"/MORE")
            assert service.starts == len(children) == 1 and service.running
        assert not service.running

    run(test())


def test_large_bodies_pass_unchanged_in_both_directions():
    async def test():
        body = bytes(range(256)) * 8000
        async with OnDemandService(server_command) as service:
            port = await service.listen()
            assert await request(port, "/", body) == (200, body)

    run(test())


def test_it_stops_after_idling_and_comes_back(children):
    async def test():
        async with OnDemandService(server_command, idle=0.01) as service:
            port = await service.listen()
            assert await request(port, "/a") == (200, b"/A")
            await until(lambda: children[0].poll() is not None)
            assert await request(port, "/b") == (200, b"/B")
            assert service.starts == 2

    run(test())


def test_it_is_not_stopped_while_anything_is_in_flight(children):
    async def test():
        async with OnDemandService(server_command, idle=1000) as service:
            port = await service.listen()
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(b"POST / HTTP/1.1\r\nContent-Length: 4\r\n\r\nab")
            await until(lambda: service.running and service._change is None)
            async with service.use():
                assert service._timer is None
                service._expire()  # even if a timer went off now
                assert service._change is None
            assert service._timer is None  # the connection is still there
            service._expire()
            assert service._change is None and service.running
            writer.write(b"cd")
            assert (await reader.read()).endswith(b"abcd")
            writer.close()
            await writer.wait_closed()
            await until(lambda: service._timer is not None)  # now the idle time begins
            service._expire()
            await until(lambda: not service.running)
            assert len(children) == 1

    run(test())


def test_a_request_during_the_stop_waits_and_starts_anew(children):
    async def test():
        async with quick_service(idle=1000) as service:
            async with service.use():
                assert service.running
            service._expire()
            async with service.use():  # the stop has just been decided
                assert children[0].poll() is not None and service.starts == 2
                assert service.running

    run(test())


def test_a_start_that_takes_too_long_is_ended_and_can_be_repeated(children):
    async def test():
        commands = [lambda port: DEAF, server_command]
        async with OnDemandService(
            lambda port: commands[min(service.starts, 2) - 1](port), start_timeout=0.3
        ) as service:
            port = await service.listen()
            answers = await asyncio.gather(*(request(port, "/") for _ in range(3)))
            assert answers == [(503, b"")] * 3  # all of them waited for the same start
            assert len(children) == 1 and children[0].poll() is not None
            service.start_timeout = 15
            assert await request(port, "/now") == (200, b"/NOW")

    run(test())


def test_a_service_that_ends_at_once_is_reported_without_waiting(children):
    async def test():
        command = [sys.executable, "-I", "-S", "-c", "raise SystemExit(3)"]
        async with OnDemandService(lambda port: command) as service:
            with pytest.raises(ServiceUnavailable, match="code 3"):
                async with service.use():
                    pytest.fail("it is not there")
        async with OnDemandService(lambda port: ["no-such-program-here"]) as service:
            with pytest.raises(ServiceUnavailable):
                async with service.use():
                    pytest.fail("it is not there")
            assert not service.running

    run(test())


def test_a_crashed_service_is_started_by_the_next_request(children):
    async def test():
        async with OnDemandService(server_command) as service:
            port = await service.listen()
            assert await request(port, "/a") == (200, b"/A")
            children[0].kill()
            children[0].wait()
            assert await request(port, "/b") == (200, b"/B")
            assert service.starts == 2

    run(test())


def test_a_caller_that_gives_up_does_not_disturb_the_others():
    async def test():
        is_ready = asyncio.Event()

        async def ready(port):
            return await is_ready.wait()

        async with OnDemandService(lambda port: DEAF, ready=ready) as service:

            async def ask():
                async with service.use():
                    return service.running

            impatient, patient = asyncio.create_task(ask()), asyncio.create_task(ask())
            await until(lambda: service.running)
            impatient.cancel()
            await asyncio.wait({impatient})
            is_ready.set()
            assert await patient is True
            assert impatient.cancelled() and service.starts == 1 and service._in_flight == 0

    run(test())


def test_an_own_test_of_readiness_is_respected():
    async def test():
        answers = iter([False, False, True])

        async def ready(port):
            return next(answers)

        async with OnDemandService(lambda port: DEAF, ready=ready) as service:
            async with service.use():
                assert service.running
            assert next(answers, None) is None

    run(test())


def test_close_ends_a_start_and_everything_in_flight(children):
    async def test():
        before = asyncio.all_tasks()
        service = OnDemandService(lambda port: DEAF)
        port = await service.listen()
        client = asyncio.create_task(request(port, "/"))
        inside = asyncio.create_task(service.use().__aenter__())
        await until(lambda: service.running and service._in_flight == 2)
        await service.close()
        assert not service.running and children[0].poll() is not None
        with pytest.raises(ServiceUnavailable, match="closed"):
            await inside
        with pytest.raises((OSError, IndexError)):  # an aborted connection, or an empty answer
            await client
        await service.close()
        with pytest.raises(ServiceUnavailable, match="closed"):
            async with service.use():
                pytest.fail("closed")
        with pytest.raises(RuntimeError):
            await service.listen()
        assert asyncio.all_tasks() == before

    run(test())


def test_a_cancelled_close_still_leaves_no_process(children):
    async def test():
        service = quick_service(stop_timeout=1000)
        async with service.use():
            children[0].terminate = lambda: None  # a service that does not listen to the request
            closing = asyncio.create_task(service.close())
            await until(lambda: closing.done() or service._closed)
            await asyncio.sleep(0)
            closing.cancel()
            await asyncio.wait({closing})
        assert closing.cancelled() and children[0].poll() is not None

    run(test())


def test_a_relay_cancelled_at_its_very_end_still_closes_its_connection(monkeypatch):
    async def test():
        requesting, ending, release, opened = asyncio.Event(), asyncio.Event(), asyncio.Event(), []

        async def copy(reader, writer):
            if writer is None:  # the answer has been passed on
                await requesting.wait()
                return
            requesting.set()
            try:
                await asyncio.sleep(1000)
            finally:  # the request takes its time to end
                ending.set()
                await release.wait()

        connect = asyncio.open_connection

        async def open_connection(*address):
            streams = await connect(*address)
            opened.append(streams[1])
            return streams

        monkeypatch.setattr(optimized, "_copy", copy)
        monkeypatch.setattr(optimized.asyncio, "open_connection", open_connection)
        service = await asyncio.start_server(lambda _, writer: writer.close(), "127.0.0.1", 0)
        async with service:
            port = service.sockets[0].getsockname()[1]
            relay = asyncio.create_task(optimized._connect_through(None, None, port))
            await ending.wait()
            relay.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await relay
            assert opened[0].transport.is_closing()

    run(test())


def test_a_service_that_will_not_end_is_killed(children):
    async def test():
        service = quick_service(stop_timeout=0.05)
        async with service.use():
            children[0].terminate = lambda: None
        await service.close()
        assert children[0].poll() is not None

    run(test())


@pytest.mark.parametrize("options", [{"idle": -1}, {"start_timeout": 0}, {"stop_timeout": -1}])
def test_wrong_times_are_refused(options):
    with pytest.raises(ValueError, match="start_timeout"):
        OnDemandService(server_command, **options)


def test_the_benchmark_shows_no_service_in_the_pauses():
    load = SUITE.datasets["small"]()
    always, on_demand = (variant.run(load) for variant in SUITE.variants)
    assert SUITE.equivalent(always, on_demand)
    assert (always.resident_pauses, on_demand.resident_pauses) == (always.pauses, 0)
