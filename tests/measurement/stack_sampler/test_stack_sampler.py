import random
import threading
from types import SimpleNamespace

import pytest

from velopt.measurement.stack_sampler import StackSampler, is_waiting
from velopt.measurement.stack_sampler.baseline import SuspectTimers
from velopt.measurement.stack_sampler.benchmark import SUITE


def stack(*names, file="app.py"):
    """Made-up frames, outermost function first; returns the innermost one."""
    frame = None
    for name in names:
        code = SimpleNamespace(
            co_qualname=name, co_name=name, co_filename=f"/x/{file}", co_firstlineno=1
        )
        frame = SimpleNamespace(f_code=code, f_back=frame)
    return frame


def sampled(looks, **options):
    """A sampler that has seen these looks, each a list of stacks."""
    left = iter([dict(enumerate(look)) for look in looks])
    sampler = StackSampler(frames=lambda: next(left), **options)
    for _ in looks:
        sampler.sample()
    return sampler.report()


def test_own_and_inclusive_shares():
    looks = [[stack("main", "load")]] * 1 + [[stack("main", "work", "inner")]] * 3
    report = sampled(looks)
    shares = {share.name: (share.own, share.inclusive) for share in report.functions}
    assert shares == {
        "main": (0, 1),
        "load": (0.25, 0.25),
        "work": (0, 0.75),
        "inner": (0.75, 0.75),
    }
    assert report.functions[0].name == "inner" and (report.busy, report.idle) == (4, 0)


def test_a_planted_share_is_found():
    pick = random.Random(3)
    looks = [[stack("main", "hot" if pick.random() < 0.7 else "cold")] for _ in range(2000)]
    report = sampled(looks)
    assert report.of("hot").own == pytest.approx(0.7, abs=0.04)
    assert report.of("hot").own + report.of("cold").own == pytest.approx(1)
    assert report.of("never") is None


def test_recursion_counts_once():
    report = sampled([[stack("main", "walk", "walk", "walk")], [stack("main", "walk", "leaf")]])
    assert report.of("walk").inclusive == 1 and report.of("walk").own == 0.5


def test_waiting_threads_are_left_out():
    waiting = [
        stack("run", "wait", file="threading.py"),
        stack("run", "select", file="selectors.py"),
        stack("run", "_worker", file="thread.py"),
    ]
    report = sampled([[stack("main", "work"), *waiting]] * 10)
    assert (report.busy, report.idle) == (10, 30)
    assert report.of("work").own == 1 and report.of("run") is None
    # A function of the same name elsewhere, and work called by a waiting place, are work.
    assert not is_waiting(stack("wait", file="kitchen.py"))
    assert not is_waiting(stack("_worker", file="thread.py").f_back or stack("task"))


def test_own_places_to_wait_can_be_named():
    report = sampled(
        [[stack("nap"), stack("work")]], waiting=lambda frame: frame.f_code.co_name == "nap"
    )
    assert (report.busy, report.idle) == (1, 1)


def test_threads_are_added_up():
    report = sampled([[stack("a"), stack("b"), stack("b")]] * 4)
    assert report.busy == 12 and report.of("b").own == pytest.approx(2 / 3)


def test_the_number_of_functions_is_limited():
    looks = [[stack("main", f"f{number}")] for number in range(100)]
    report = sampled(looks, max_functions=10)
    assert len(report.functions) == 11
    other = report.of("(other functions)")
    assert other.own == pytest.approx(0.91) and other.inclusive == pytest.approx(0.91)
    assert sum(share.own for share in report.functions) == pytest.approx(1)


def test_only_the_innermost_calls_are_read():
    report = sampled([[stack(*(f"f{n}" for n in range(1000)))]], depth=3)
    assert [share.name for share in report.functions] == ["f999", "f997", "f998"]


def test_the_calling_thread_is_excluded():
    here = threading.get_ident()
    sampler = StackSampler(frames=lambda: {here: stack("me"), here + 1: stack("other")})
    sampler.sample()
    assert [share.name for share in sampler.report().functions] == ["other"]


def test_nothing_seen_is_an_empty_report():
    report = StackSampler().report()
    assert report.busy == report.idle == 0 and report.functions == ()
    assert sampled([[]]).functions == ()


def busy_until(event):
    total = 0
    while not event.is_set():
        total += sum(range(50))
    return total


def test_a_real_program():
    stop, looks, enough = threading.Event(), 0, threading.Event()

    def waiting(frame):
        nonlocal looks
        looks += 1
        if looks >= 60:
            enough.set()
        return is_waiting(frame)

    worker = threading.Thread(target=busy_until, args=(stop,))
    worker.start()
    try:
        with StackSampler(interval=0.001, waiting=waiting) as sampler:
            assert enough.wait(30)
    finally:
        stop.set()
        worker.join(30)
    report = sampler.report()
    share = report.of("busy_until")
    assert share is not None and 0 < share.own <= share.inclusive <= 1
    assert share.file == __file__ and share.line == busy_until.__code__.co_firstlineno
    assert report.idle > 0  # this thread waited for the event
    assert not any("StackSampler" in name.name for name in report.functions)


def test_the_thread_ends_and_can_start_again():
    before = threading.active_count()
    sampler = StackSampler(interval=0.001)
    for _ in range(3):
        sampler.start()
        with pytest.raises(RuntimeError):
            sampler.start()
        sampler.stop()
        sampler.stop()
        assert threading.active_count() == before
    with pytest.raises(KeyError), sampler:
        raise KeyError("x")
    assert threading.active_count() == before


@pytest.mark.parametrize("options", [{"interval": 0}, {"depth": 0}, {"max_functions": 0}])
def test_impossible_arguments_are_refused(options):
    with pytest.raises(ValueError, match="interval"):
        StackSampler(**options)


def test_timers_know_only_what_they_wrap():
    timers = SuspectTimers()
    assert timers.timed(len)("abc") == 3
    assert list(timers.seconds) == ["len"] and timers.seconds["len"] >= 0


def test_the_benchmark_variants_agree():
    timers, sampler = (variant.run(5) for variant in SUITE.variants)
    assert SUITE.equivalent(timers, sampler) and not timers.named
