import asyncio
import http.client
import logging
import os

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.guarded_relay import (
    GuardedRelay,
    RelayReply,
    RelayRequest,
    Replay,
    serve_relay,
)
from velopt.measurement.guarded_relay.benchmark import _run, make_traffic, same_answers
from velopt.measurement.guarded_relay.example import main


def request(body=b"synthetic 1", path="/op", method="POST", **headers):
    return RelayRequest(method, path, headers, body)


class Service:
    def __init__(self, *answers):
        self.seen = []
        self.answers = list(answers)

    async def __call__(self, incoming):
        self.seen.append(incoming)
        await asyncio.sleep(0)
        answer = self.answers.pop(0) if self.answers else 200
        if isinstance(answer, BaseException):
            raise answer
        return RelayReply(answer, b"answer %d" % len(self.seen))


def relay_to(service, store, **options):
    options = {"budget": 10, **options}
    return GuardedRelay(
        service,
        store=store,
        allowed=[("post", "/op")],
        is_synthetic=lambda r: r.body.startswith(b"synthetic"),
        **options,
    )


def handle(relay, *requests):
    async def together():
        async with asyncio.timeout(20):
            return [await relay.handle(r) for r in requests]

    return asyncio.run(together())


def test_nothing_unmarked_or_not_allowed_leaves(tmp_path):
    service = Service()
    relay = relay_to(service, tmp_path)
    replies = handle(
        relay,
        request(b"real letter"),
        request(path="/delete"),
        request(path="/op?user=someone"),
        request(method="GET"),
    )
    assert service.seen == [] and relay.calls_used == 0
    assert {r.source for r in replies} == {"stand-in"}
    assert replies[0].reason == "not marked as synthetic data"


@pytest.mark.parametrize("verdict", [None, 1, "yes"])
def test_only_true_lets_a_request_through(tmp_path, verdict):
    service = Service()
    relay = GuardedRelay(
        service,
        store=tmp_path,
        allowed=[("POST", "/op")],
        is_synthetic=lambda r: verdict,
        budget=5,
        stand_in=lambda r, reason: RelayReply(200, b"made up"),
    )
    (reply,) = handle(relay, request())
    assert service.seen == [] and (reply.body, reply.source) == (b"made up", "stand-in")


def test_a_check_that_raises_sends_nothing(tmp_path):
    service = Service()
    relay = GuardedRelay(
        service,
        store=tmp_path,
        allowed=[("POST", "/op")],
        is_synthetic=lambda r: 1 / 0,
        budget=5,
    )
    assert handle(relay, request())[0].reason == "the check for synthetic data failed"
    assert service.seen == []


def test_parallel_requests_and_other_objects_cannot_pass_the_budget(tmp_path):
    service = Service()
    relays = [relay_to(service, tmp_path, budget=5) for _ in range(3)]

    async def burst():
        async with asyncio.timeout(20):
            return await asyncio.gather(*(relays[n % 3].handle(request()) for n in range(30)))

    replies = asyncio.run(burst())
    assert len(service.seen) == 5 == relays[0].calls_used
    assert sum(r.source == "service" for r in replies) == 5
    assert handle(relay_to(service, tmp_path, budget=5), request())[0].source == "stand-in"
    assert handle(relay_to(service, tmp_path, budget=6), request())[0].source == "service"


@pytest.mark.parametrize("status", [401, 402, 403])
def test_refused_credentials_or_payment_stop_for_good(tmp_path, status):
    service = Service(status)
    replies = handle(relay_to(service, tmp_path), request(), request())
    assert [r.source for r in replies] == ["service", "stand-in"]
    again = relay_to(service, tmp_path, budget=100)
    assert str(status) in again.stopped
    assert handle(again, request())[0].source == "stand-in" and len(service.seen) == 1


def test_failures_in_a_row_stop_also_across_restarts(tmp_path):
    service = Service(500, 200, 429, ConnectionError("to https://x?key=hidden"))
    handle(relay_to(service, tmp_path), *[request()] * 4)
    second = relay_to(service, tmp_path)
    assert second.stopped is None
    service.answers = [503]
    replies = handle(second, request(), request())
    assert [r.source for r in replies] == ["service", "stand-in"]
    assert relay_to(service, tmp_path).stopped == "3 failures in a row"
    assert len(service.seen) == 5


def test_calls_waiting_for_their_turn_do_not_go_after_a_stop(tmp_path):
    service = Service(401)
    relay = relay_to(service, tmp_path, min_interval=2.0)

    async def burst():
        replies = await asyncio.gather(*(relay.handle(request()) for _ in range(4)))
        return replies, asyncio.get_running_loop().time()

    replies, ended = run_virtual(burst(), strict=True)
    assert len(service.seen) == 1 == relay.calls_used
    assert ended == pytest.approx(1006.0)
    assert sum(r.source == "stand-in" for r in replies) == 3


def test_calls_start_apart(tmp_path):
    starts = []

    async def service(incoming):
        starts.append(asyncio.get_running_loop().time())
        return RelayReply(200)

    relay = relay_to(service, tmp_path, min_interval=1.5)

    async def burst():
        await asyncio.gather(*(relay.handle(request()) for _ in range(4)))

    run_virtual(burst(), strict=True)
    assert starts == pytest.approx([1000.0, 1001.5, 1003.0, 1004.5])


def test_secrets_reach_neither_the_store_nor_the_log(tmp_path, caplog):
    async def service(incoming):
        assert incoming.headers["Authorization"] == "Bearer sk-very-secret-1"
        return RelayReply(
            401,
            b"wrong key sk-very-secret-1 and query-secret-2",
            {"Set-Cookie": "session=abc", "Content-Type": "text/plain"},
        )

    relay = GuardedRelay(
        service,
        store=tmp_path,
        allowed=[("POST", "/op?key=query-secret-2")],
        is_synthetic=lambda r: True,
        budget=5,
    )
    sent = request(path="/op?key=query-secret-2", Authorization="Bearer sk-very-secret-1")
    with caplog.at_level(logging.DEBUG):
        handle(relay, sent, sent)
    stored = b"".join(p.read_bytes() for p in tmp_path.iterdir())
    (replayed,) = handle(Replay(tmp_path), sent)
    assert replayed.body == b"wrong key [removed] and [removed]"
    assert replayed.headers == {"content-type": "text/plain"}
    for text in (stored.decode(), caplog.text, repr(sent)):
        assert "secret" not in text and "session" not in text


def test_a_cancelled_call_stays_counted_and_is_not_replayed(tmp_path):
    started = asyncio.Event()

    async def service(incoming):
        started.set()
        await asyncio.sleep(3600)

    relay = relay_to(service, tmp_path, budget=1)

    async def cancel():
        task = asyncio.ensure_future(relay.handle(request()))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run_virtual(cancel(), strict=True)
    assert relay.calls_used == 1
    assert handle(Replay(tmp_path), request())[0].source == "missing"


def test_a_call_that_hangs_is_a_failure(tmp_path):
    async def service(incoming):
        await asyncio.sleep(3600)

    relay = relay_to(service, tmp_path, timeout=5, max_failures=1)
    reply = run_virtual(relay.handle(request()), strict=True)
    assert (reply.status, reply.source) == (502, "error")
    assert relay.stopped == "1 failures in a row"


def test_a_recording_is_written_whole_or_not_at_all(tmp_path, monkeypatch):
    real = os.replace
    calls = []

    def broken(source, target):
        calls.append(target)
        if len(calls) == 2:
            raise OSError("disk full")
        real(source, target)

    monkeypatch.setattr(os, "replace", broken)
    relay = relay_to(Service(), tmp_path, budget=1)
    with pytest.raises(OSError, match="disk full"):
        handle(relay, request())
    assert [p.name for p in tmp_path.iterdir()] == ["000001.json"]
    assert relay.calls_used == 1
    assert handle(Replay(tmp_path), request())[0].source == "missing"


def test_replay_gives_equal_requests_their_answers_in_order(tmp_path):
    handle(relay_to(Service(), tmp_path), request(), request(b"synthetic 2"), request())
    asked = [request(), request(), request(b"synthetic 2"), request(), request(b"other")]
    for _ in range(2):
        replay = Replay(tmp_path)
        replies = handle(replay, *asked)
        assert [r.body for r in replies[:3]] == [b"answer 1", b"answer 3", b"answer 2"]
        assert [r.reason for r in replies[3:]] == [
            "all recorded answers are used",
            "no recording fits",
        ]
        assert replay.missing == 2


def test_behind_http(tmp_path):
    service = Service()
    relay = relay_to(service, tmp_path)

    def ask(address, body):
        connection = http.client.HTTPConnection(address.removeprefix("http://"), timeout=10)
        try:
            connection.request("POST", "/op", body)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    async def both():
        async with asyncio.timeout(20), serve_relay(relay.handle) as address:
            return [
                await asyncio.to_thread(ask, address, b"synthetic"),
                await asyncio.to_thread(ask, address, b"real"),
            ]

    first, second = asyncio.run(both())
    assert first == (200, b"answer 1") and second[0] == 403 and len(service.seen) == 1


def test_impossible_settings_are_refused(tmp_path):
    for options in ({"budget": -1}, {"max_failures": 0}, {"min_interval": -1}, {"timeout": 0}):
        with pytest.raises(ValueError):
            relay_to(Service(), tmp_path, **options)
    with pytest.raises(NotADirectoryError):
        Replay(tmp_path / "missing")


def test_benchmark_and_example(capsys):
    traffic = make_traffic(5, 20)
    direct = asyncio.run(_run(traffic, guarded=False))
    relayed = asyncio.run(_run(traffic, guarded=True))
    assert same_answers(direct, relayed)
    assert (relayed.reached, relayed.unmarked_left, relayed.calls_in_replay) == (40, 0, 0)
    assert direct.unmarked_left == 5 and direct.calls_in_replay == direct.reached
    main()
    assert "replayed without the service" in capsys.readouterr().out
