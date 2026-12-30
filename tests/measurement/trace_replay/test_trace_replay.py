import asyncio
import collections
import itertools

import pytest

from velopt.measurement.trace_replay import (
    TracedRequest,
    generate_trace,
    key_space,
    replay_trace,
)
from velopt.measurement.trace_replay.baseline import send_shuffled
from velopt.measurement.trace_replay.benchmark import SUITE, record


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.now += seconds


def trace_of(keys, gap=1.0, start=50.0):
    return [TracedRequest(start + n * gap, f"p{n % 2}", key) for n, key in enumerate(keys)]


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 10))


@pytest.mark.parametrize("speed", [1, 4, 0.5])
def test_order_and_gaps_are_kept(speed):
    clock, seen = Clock(), []

    async def send(request):
        seen.append((clock.now, request))

    trace = [TracedRequest(at, "p", at) for at in (7.0, 7.0, 9.0, 17.0)]
    report = run(replay_trace(trace, send, speed=speed, clock=clock, sleep=clock.sleep))
    assert [request for _, request in seen] == trace
    assert report.seconds == pytest.approx(10 / speed)
    assert report.latest_start == pytest.approx(0) and report.errors == {}
    # a request runs at the next switch of tasks, so its time is that of the following sleep
    assert seen[0][0] == seen[1][0] == 100


def test_the_report_describes_what_was_sent():
    clock = Clock()

    async def send(request):
        await asyncio.sleep(0)

    trace = trace_of("abacab")
    report = run(replay_trace(trace, send, clock=clock, sleep=clock.sleep))
    assert report.space == key_space(trace)
    assert (report.space.keys, report.space.identities, report.space.requests) == (3, 2, 6)
    assert report.space.repeat_share == 0.5
    assert report.space.repeat_distance == 2  # a after 2, a after 2, b after 4


def test_slow_answers_do_not_hold_later_requests_back():
    clock, started = Clock(), []

    async def replay():
        answer = asyncio.Event()

        async def send(request):
            started.append(request.key)
            if len(started) == 5:
                answer.set()
            await answer.wait()

        return await replay_trace(trace_of("abcde"), send, clock=clock, sleep=clock.sleep)

    assert run(replay()).errors == {}
    assert started == list("abcde")


def test_the_limit_of_open_requests_makes_later_ones_late():
    clock = Clock()
    in_flight = most = 0

    async def send(request):
        nonlocal in_flight, most
        in_flight += 1
        most = max(most, in_flight)
        for _ in range(3):
            await asyncio.sleep(0)
        clock.now += 5
        in_flight -= 1

    report = run(
        replay_trace(trace_of("abcdef"), send, max_in_flight=2, clock=clock, sleep=clock.sleep)
    )
    assert most == 2
    assert report.latest_start > 5


def test_failures_are_counted_and_the_rest_is_sent():
    clock, sent = Clock(), []

    async def send(request):
        sent.append(request.key)
        if request.key == "b":
            raise TimeoutError
        if request.key == "c":
            raise ValueError

    report = run(replay_trace(trace_of("abcb"), send, clock=clock, sleep=clock.sleep))
    assert sent == list("abcb")
    assert report.errors == {"TimeoutError": 2, "ValueError": 1}


def test_cancelling_the_replay_cancels_the_open_requests():
    clock, ended = Clock(), []

    async def replay():
        before = asyncio.all_tasks()
        all_open = asyncio.Event()

        async def send(request):
            if request.key == "c":
                all_open.set()
            try:
                await asyncio.Event().wait()
            finally:
                ended.append(request.key)

        task = asyncio.create_task(
            replay_trace(trace_of("abc"), send, clock=clock, sleep=clock.sleep)
        )
        await all_open.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert sorted(ended) == ["a", "b", "c"]
        assert asyncio.all_tasks() == before

    run(replay())


def test_with_the_real_clock():
    async def send(request):
        await asyncio.sleep(0)

    report = run(replay_trace(trace_of("abc", gap=0.01), send))
    assert report.seconds >= 0.019


def test_empty_traces():
    async def send(request):
        raise AssertionError("nothing to send")

    report = run(replay_trace([], send))
    space = report.space
    assert space == key_space([])
    assert (space.keys, space.repeat_share, space.repeat_distance) == (0, 0, None)


def test_wrong_arguments():
    async def send(request):
        raise AssertionError("must not start")

    backwards = [TracedRequest(2, "p", "a"), TracedRequest(1, "p", "b")]
    with pytest.raises(ValueError, match="order of time"):
        run(replay_trace(backwards, send))
    for wrong in (
        {"speed": 0},
        {"speed": -1},
        {"speed": float("nan")},
        {"speed": float("inf")},
        {"max_in_flight": 0},
    ):
        with pytest.raises(ValueError):
            run(replay_trace(trace_of("a"), send, **wrong))
    good = {"keys": 5, "identities": 2, "rate": 1.0}
    for wrong in (
        {"keys": 11},
        {"keys": 0},
        {"identities": 11},
        {"identities": 0},
        {"rate": 0},
        {"skew": -1},
        {"locality": 1.5},
        {"recent": 0},
    ):
        with pytest.raises(ValueError):
            generate_trace(10, **(good | wrong))


@pytest.mark.parametrize("locality", [0, 0.5, 1])
@pytest.mark.parametrize("keys", [1, 300, 1000])
def test_a_generated_trace_has_the_stated_numbers(keys, locality):
    trace = generate_trace(1000, keys=keys, identities=70, rate=5, locality=locality, seed=2)
    space = key_space(trace)
    assert (space.requests, space.keys, space.identities) == (1000, keys, 70)
    assert space.repeat_share == (1000 - keys) / 1000
    assert all(a.at <= b.at for a, b in itertools.pairwise(trace))
    assert 150 < trace[-1].at < 260  # 1000 requests, five per second
    again = generate_trace(1000, keys=keys, identities=70, rate=5, locality=locality, seed=2)
    assert trace == again


def test_skew_and_locality_do_what_they_say():
    def trace(**settings):
        return generate_trace(4000, keys=1000, identities=10, rate=1, seed=4, **settings)

    def busiest(requests):
        counts = collections.Counter(request.key for request in requests)
        return sum(count for _, count in counts.most_common(10)) / len(requests)

    assert busiest(trace(skew=1.2)) > 5 * busiest(trace(skew=0))
    far = key_space(trace(skew=0)).repeat_distance
    near = key_space(trace(skew=0, locality=0.9, recent=20)).repeat_distance
    assert near < 60 < far


def test_only_the_replay_finds_the_true_hit_share():
    small, shuffled, replayed = (
        SUITE.observe(variant.run(record(2000))) for variant in SUITE.variants
    )
    assert small["hit_percent_found"] > 90 and small["wrong_by_points"] > 30
    assert shuffled["wrong_by_points"] > 5
    assert replayed["wrong_by_points"] < 0.5


def test_the_usual_way_sends_few_different_keys():
    sent = []

    async def send(request):
        sent.append(request.key)

    trace = record(500).trace
    assert run(send_shuffled(trace, send, distinct=20)) == 500
    assert len(sent) == 500 and len(set(sent)) <= 20 < key_space(trace).keys
