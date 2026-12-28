import asyncio
import contextvars
import random
import threading

import pytest

from velopt.measurement.stage_times import StageClock, baseline
from velopt.measurement.stage_times.benchmark import HandClock, replay, requests


@pytest.fixture
def hand():
    return HandClock()


def test_parallel_spans_are_not_summed_twice(hand):
    clock = StageClock(clock=hand)
    spans = [clock.stage("download", waiting=True) for _ in range(3)]
    lanes = [contextvars.copy_context() for _ in spans]
    for lane, span in zip(lanes, spans, strict=True):
        lane.run(span.__enter__)
        hand.now += 1
    hand.now += 7
    for lane, span in zip(lanes, spans, strict=True):
        lane.run(span.__exit__, None, None, None)
    report = clock.report()
    stage = report.stages["download"]
    assert stage.count == 3 and stage.total == 10 + 9 + 8
    assert stage.elapsed == 10 and stage.longest == 10
    assert report.waiting == 10 and report.working == 0 and report.untracked == 0


def test_exclusive_time_leaves_inner_stages_out(hand):
    clock = StageClock(clock=hand)
    with clock.stage("request"):
        hand.now += 1
        with clock.stage("query"):
            hand.now += 2
            with clock.stage("pool", waiting=True):
                hand.now += 4
            hand.now += 8
        hand.now += 16
    hand.now += 32
    report = clock.report()
    assert {name: s.exclusive for name, s in report.stages.items()} == {
        "request": 17,
        "query": 10,
        "pool": 4,
    }
    assert report.stages["request"].total == 31
    assert (report.working, report.waiting, report.untracked) == (27, 4, 32)
    assert report.elapsed == 63


def test_work_beside_waiting_counts_as_work(hand):
    clock = StageClock(clock=hand)
    other = contextvars.copy_context()
    waiting, working = clock.stage("wait", waiting=True), clock.stage("work")
    waiting.__enter__()
    hand.now += 1
    other.run(working.__enter__)
    hand.now += 2
    other.run(working.__exit__, None, None, None)
    hand.now += 4
    waiting.__exit__(None, None, None)
    report = clock.report()
    assert (report.working, report.waiting) == (2, 5)


def test_an_inner_task_that_outlives_its_outer_span(hand):
    clock = StageClock(clock=hand)
    outer, inner, late = clock.stage("outer"), clock.stage("inner"), clock.stage("late")
    outer.__enter__()
    lane = contextvars.copy_context()
    hand.now += 1
    lane.run(inner.__enter__)
    hand.now += 2
    outer.__exit__(None, None, None)
    hand.now += 4
    lane.run(inner.__exit__, None, None, None)
    lane.run(late.__enter__)  # its outer span is closed, so it stands alone
    hand.now += 8
    lane.run(late.__exit__, None, None, None)
    report = clock.report()
    assert report.stages["outer"].exclusive == 1 and report.stages["outer"].total == 3
    assert report.stages["inner"].total == 6 and report.stages["late"].exclusive == 8
    assert report.working == report.elapsed == 15


class EverySpan:
    """The slow reference: stores all spans and looks at every moment between two events."""

    def __init__(self, spans):
        self.spans = spans
        self.times = sorted({t for s in spans for t in (s["start"], s["end"])})

    def moments(self):
        for start, end in zip(self.times, self.times[1:], strict=False):
            yield end - start, [s for s in self.spans if s["start"] <= start and s["end"] >= end]

    def split(self):
        working = waiting = 0
        for length, alive in self.moments():
            inner = [s for s in alive if not any(o["parent"] is s for o in alive)]
            if any(not s["waiting"] for s in inner):
                working += length
            elif inner:
                waiting += length
        return working, waiting

    def stage(self, name):
        own = [s for s in self.spans if s["name"] == name]
        elapsed = sum(n for n, alive in self.moments() if any(s["name"] == name for s in alive))
        exclusive = sum(
            n
            for n, alive in self.moments()
            for s in alive
            if s["name"] == name and not any(o["parent"] is s for o in alive)
        )
        return len(own), sum(s["end"] - s["start"] for s in own), elapsed, exclusive


@pytest.mark.parametrize("seed", range(12))
def test_random_schedules_agree_with_a_reference_that_stores_everything(hand, seed):
    pick = random.Random(seed)
    clock, alive, done = StageClock(clock=hand), [], []
    for _ in range(80):
        hand.now += pick.randint(0, 5)
        closable = [s for s in alive if not any(o["parent"] is s for o in alive)]
        if closable and pick.random() < 0.45:
            span = pick.choice(closable)
            span["lane"].run(span["cm"].__exit__, None, None, None)
            span["end"] = hand.now
            alive.remove(span)
            done.append(span)
        else:
            parent = pick.choice([None, *alive])
            lane = parent["lane"].copy() if parent else contextvars.Context()
            name, waiting = pick.choice("abcd"), pick.random() < 0.5
            span = {"name": name, "waiting": waiting, "parent": parent, "lane": lane}
            span |= {"cm": clock.stage(name, waiting=waiting), "start": hand.now}
            lane.run(span["cm"].__enter__)
            alive.append(span)
    for span in reversed(alive):
        hand.now += pick.randint(0, 5)
        span["lane"].run(span["cm"].__exit__, None, None, None)
        span["end"] = hand.now
        done.append(span)
    report, truth = clock.report(), EverySpan(done)
    assert (report.working, report.waiting) == truth.split()
    assert report.working + report.waiting + report.untracked == report.elapsed == hand.now
    for name, seen in report.stages.items():
        assert (seen.count, seen.total, seen.elapsed, seen.exclusive) == truth.stage(name)


def test_open_spans_are_in_the_elapsed_time_of_a_report(hand):
    clock = StageClock(clock=hand)
    with clock.stage("long"):
        hand.now += 5
        first = clock.report()
        hand.now += 5
    assert first.stages["long"].elapsed == 5 and first.stages["long"].count == 0
    assert clock.report().stages["long"].elapsed == 10


def test_names_beyond_the_limit_are_added_up_as_other(hand):
    clock = StageClock(max_stages=2, clock=hand)
    for number in range(100):
        with clock.stage(f"user-{number}"):
            hand.now += 1
    stages = clock.report().stages
    assert set(stages) == {"user-0", "user-1", "other"}
    assert stages["other"].count == 98 and sum(s.total for s in stages.values()) == 100


def test_an_exception_closes_the_span_and_passes_through(hand):
    clock = StageClock(clock=hand)
    with pytest.raises(KeyError), clock.stage("bad"):
        hand.now += 3
        raise KeyError("x")
    hand.now += 1
    report = clock.report()
    assert report.stages["bad"].total == 3 and report.untracked == 1


def test_a_span_is_used_once(hand):
    clock = StageClock(clock=hand)
    span = clock.stage("once")
    with span:
        hand.now += 1
    with pytest.raises(RuntimeError, match="once"), span:
        pass
    assert clock.report().stages["once"].count == 1


def test_two_clocks_do_not_see_each_other(hand):
    first, second = StageClock(clock=hand), StageClock(clock=hand)
    with first.stage("a"):
        hand.now += 1
        with second.stage("b"):
            hand.now += 2
            with first.stage("c"):
                hand.now += 4
    assert first.report().stages["a"].exclusive == 3
    assert second.report().stages["b"].exclusive == 6


def test_real_tasks_overlap_and_inherit_their_outer_span():
    async def run():
        clock = StageClock()
        everybody = asyncio.Barrier(5)

        async def fetch():
            with clock.stage("fetch", waiting=True):
                await everybody.wait()

        with clock.stage("load"):
            await asyncio.gather(*(fetch() for _ in range(5)))
        return clock.report()

    report = asyncio.run(asyncio.wait_for(run(), 10))
    fetch, load = report.stages["fetch"], report.stages["load"]
    assert fetch.count == 5 and fetch.elapsed <= load.elapsed
    assert load.exclusive == pytest.approx(load.total - fetch.elapsed)


def test_threads_lose_no_span(hand):
    clock, start = StageClock(clock=hand), threading.Barrier(8)

    def work():
        start.wait(timeout=10)
        for _ in range(300):
            with clock.stage("outer"), clock.stage("inner"):
                pass

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
        assert not thread.is_alive()
    hand.now += 1  # nothing may still count as open
    report = clock.report()
    assert report.stages["outer"].count == report.stages["inner"].count == 2400
    assert report.untracked == 1


def test_the_whole_time_equals_the_one_timer_and_sums_exceed_it(hand):
    work = requests(50)
    one, summed = baseline.OneTimer(hand), baseline.SummedParts(hand)
    replay(work, hand, one.stage)
    first = one.elapsed()
    replay(work, hand, summed.stage)
    assert first == pytest.approx(summed.elapsed() - first)
    assert sum(summed.parts.values()) > first


def test_a_wrong_limit_is_refused():
    with pytest.raises(ValueError, match="max_stages"):
        StageClock(max_stages=0)
