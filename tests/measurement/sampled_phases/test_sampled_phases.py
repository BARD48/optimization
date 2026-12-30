import asyncio
import contextvars
import random
import threading

import pytest

from velopt.measurement.sampled_phases import PhaseSampler


class Clock:
    def __init__(self):
        self.now, self.reads = 0.0, 0

    def __call__(self):
        self.reads += 1
        return self.now


@pytest.fixture
def clock():
    return Clock()


def request(sampler, clock, *, parse=1.0, query=2.0, rest=1.0):
    with sampler.call("request") as call:
        with sampler.phase("parse"):
            clock.now += parse
        with sampler.phase("query"):
            clock.now += query
        clock.now += rest
    return call.detailed


def test_totals_of_all_and_shares_of_the_sample(clock):
    sampler = PhaseSampler(every=5, clock=clock)
    detailed = [request(sampler, clock) for _ in range(20)]
    assert detailed == [number % 5 == 0 for number in range(20)]
    report = sampler.report()["request"]
    assert (report.calls, report.sampled, report.errors) == (20, 4, 0)
    assert (report.total, report.longest) == (80.0, 4.0)
    assert report.phases["parse"].share == 0.25 and report.phases["query"].share == 0.5
    assert report.phases["query"].estimated_total == 40.0
    assert report.phases["query"].per_call == 1.0
    assert report.unexplained == 0.25


def test_the_estimate_is_scaled_by_time_and_not_by_number(clock):
    sampler = PhaseSampler(every=2, clock=clock)
    for number in range(100):  # the calls outside the sample are three times as long
        size = 3.0 if number % 2 else 1.0
        request(sampler, clock, parse=size, query=2 * size, rest=size)
    report = sampler.report()["request"]
    assert report.phases["query"].estimated_total == pytest.approx(
        400.0
    )  # not twice the sample's 100


def test_a_call_outside_the_sample_reads_the_clock_twice(clock):
    sampler = PhaseSampler(every=1000, clock=clock)
    request(sampler, clock)
    assert clock.reads == 6
    clock.reads = 0
    for _ in range(100):
        request(sampler, clock)
    assert clock.reads == 200
    with sampler.call("request"):
        first, second = sampler.phase("a"), sampler.phase("b")
        assert first is second  # one shared object, nothing is made


def test_a_phase_outside_any_call_does_nothing(clock):
    sampler = PhaseSampler(every=1, clock=clock)
    with sampler.phase("alone"):
        pass
    assert clock.reads == 0 and sampler.report() == {}


def test_inner_phases_are_taken_off_the_outer_one(clock):
    sampler = PhaseSampler(every=1, clock=clock)
    with sampler.call("c"), sampler.phase("outer"):
        clock.now += 1.0
        for _ in range(2):
            with sampler.phase("inner"):
                clock.now += 3.0
                with sampler.phase("outer"):  # the same name again, deeper
                    clock.now += 0.5
        clock.now += 1.0
    phases = sampler.report()["c"].phases
    assert phases["inner"].estimated_total == 6.0 and phases["inner"].per_call == 2
    assert phases["outer"].estimated_total == 3.0 and phases["outer"].per_call == 3
    assert sampler.report()["c"].unexplained == 0.0


def test_nested_calls_keep_their_phases_to_themselves(clock):
    sampler = PhaseSampler(every=2, clock=clock)

    def inner():
        with sampler.call("inner"), sampler.phase("work"):
            clock.now += 1.0

    for _ in range(2):  # of "outer" only the first is sampled; "inner" is 1st, 2nd, 3rd, 4th
        with sampler.call("outer"):
            inner()
            inner()
            with sampler.phase("own"):
                clock.now += 2.0
    report = sampler.report()
    assert set(report["outer"].phases) == {"own"}
    assert report["outer"].phases["own"].share == 0.5
    assert (report["inner"].calls, report["inner"].sampled) == (4, 2)
    assert report["inner"].phases["work"].estimated_total == 4.0


def test_exceptions_pass_through_and_everything_is_closed(clock):
    sampler = PhaseSampler(every=1, clock=clock)
    with pytest.raises(KeyError, match="own"), sampler.call("c"), sampler.phase("p"):
        clock.now += 2.0
        raise KeyError("own")
    report = sampler.report()["c"]
    assert (report.calls, report.errors, report.total) == (1, 1, 2.0)
    assert report.phases["p"].share == 1.0
    reads = clock.reads
    with sampler.phase("after"):  # no call is open any more
        pass
    assert clock.reads == reads


def test_a_random_sample_is_the_same_for_the_same_seed(clock):
    def chosen(seed):
        sampler = PhaseSampler(every=10, seed=seed, clock=clock)
        return [request(sampler, clock) for _ in range(2000)]

    assert chosen(1) == chosen(1) != chosen(2)
    assert 150 < sum(chosen(3)) < 250


def test_a_pattern_in_the_calls_fools_the_fixed_step_but_not_chance(clock):
    def share(**options):
        sampler = PhaseSampler(every=10, clock=clock, **options)
        for number in range(2000):  # each tenth call, and the very first, only queries
            special = number % 10 == 0
            request(sampler, clock, parse=0.0 if special else 1.0, query=1.0, rest=0.0)
        return sampler.report()["request"].phases["parse"].share

    assert share() == 0.0
    assert share(seed=4) == pytest.approx(1800 / 3800, abs=0.05)


def test_estimates_are_close_to_the_truth(clock):
    pick, sampler = random.Random(6), PhaseSampler(every=20, seed=1, clock=clock)
    truth = 0.0
    for _ in range(4000):
        parse, query = pick.random(), 3 * pick.random()
        truth += query
        request(sampler, clock, parse=parse, query=query, rest=pick.random())
    report = sampler.report()["request"]
    assert report.phases["query"].estimated_total == pytest.approx(truth, rel=0.1)


def test_tasks_side_by_side_do_not_mix():
    sampler = PhaseSampler(every=1)

    async def job(name, phases):
        with sampler.call(name):
            for number in range(phases):
                with sampler.phase(f"{name} {number}"):
                    await asyncio.sleep(0)

    async def main():
        await asyncio.gather(*(job(f"job {n}", n + 1) for n in range(8)))

    asyncio.run(main())
    report = sampler.report()
    for number in range(8):
        name = f"job {number}"
        assert set(report[name].phases) == {f"{name} {k}" for k in range(number + 1)}


def test_a_child_task_and_a_worker_thread_belong_to_the_call():
    sampler = PhaseSampler(every=1)

    def in_thread():
        with sampler.phase("thread"):
            pass

    async def child():
        with sampler.phase("task"):
            await asyncio.sleep(0)

    async def main():
        with sampler.call("c"):
            await asyncio.create_task(child())
            await asyncio.to_thread(in_thread)

    asyncio.run(main())
    assert set(sampler.report()["c"].phases) == {"task", "thread"}


def test_a_phase_that_ends_after_its_call_is_not_counted(clock):
    sampler = PhaseSampler(every=1, clock=clock)
    with sampler.call("c"):
        late = sampler.phase("late")
        context = contextvars.copy_context()
        context.run(late.__enter__)
        clock.now += 1.0
    context.run(late.__exit__, None, None, None)
    report = sampler.report()["c"]
    assert report.total == 1.0 and report.phases == {}


def test_threads_add_up():
    sampler = PhaseSampler(every=10)

    def work():
        for _ in range(200):
            with sampler.call("c"), sampler.phase("p"):
                pass

    threads = [threading.Thread(target=work) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    report = sampler.report()["c"]
    assert (report.calls, report.sampled, report.phases["p"].per_call) == (1000, 100, 1.0)


def test_two_samplers_do_not_see_each_other(clock):
    one, two = PhaseSampler(every=1, clock=clock), PhaseSampler(every=1, clock=clock)
    with one.call("c"), two.phase("foreign"):
        clock.now += 1.0
    assert one.report()["c"].phases == {} and two.report() == {}


def test_calls_without_any_time_give_no_division_by_zero(clock):
    sampler = PhaseSampler(every=1, clock=clock)
    request(sampler, clock, parse=0.0, query=0.0, rest=0.0)
    report = sampler.report()["request"]
    assert report.phases["parse"].share == 0.0 and report.total == 0.0


def test_wrong_use_is_refused():
    with pytest.raises(ValueError, match="every"):
        PhaseSampler(0)
    call = PhaseSampler().call("c")
    with call, pytest.raises(RuntimeError, match="entered once"):
        call.__enter__()
