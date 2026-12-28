import asyncio
import gc
import os
import subprocess
import sys
import threading
from dataclasses import replace

import pytest

from velopt.measurement.retained_memory import (
    MemoryAnatomy,
    explain_retained,
    memory_anatomy,
)
from velopt.measurement.retained_memory.baseline import looks_like_a_leak
from velopt.measurement.retained_memory.benchmark import SUITE, make_processes
from velopt.measurement.retained_memory.optimized import _live_python

MIB = 2**20
COLD = MemoryAnatomy(
    resident=100 * MIB,
    live_python=40 * MIB,
    blocks=400_000,
    allocator_used=20 * MIB,
    allocator_free=2 * MIB,
    garbage=0,
    tasks=2,
    threads=3,
    handles=20,
)
LOADED = replace(COLD, resident=500 * MIB, live_python=400 * MIB, handles=300, tasks=90)


def grown(**by):
    return replace(COLD, **{name: getattr(COLD, name) + more for name, more in by.items()})


@pytest.mark.parametrize(
    ("idle", "kind", "word"),
    [
        (COLD, "settled", "0.0 MiB above"),
        (grown(resident=8 * MIB), "settled", "8.0 MiB"),
        (grown(resident=-9 * MIB), "settled", "-9.0 MiB"),
        (grown(resident=300 * MIB, live_python=250 * MIB), "live objects grew", "250.0 MiB"),
        (grown(live_python=8 * MIB + 1), "live objects grew", "8.0 MiB"),
        (grown(tasks=6), "live objects grew", "6 more tasks"),
        (grown(threads=6), "live objects grew", "6 more threads"),
        (grown(tasks=5, threads=5, handles=5), "settled", ""),
        (grown(handles=6), "handles grew", "6 more handles"),
        (grown(handles=99, live_python=99 * MIB), "handles grew", "99 more handles"),
        (grown(resident=300 * MIB, allocator_free=280 * MIB), "retained by the allocator", "280.0"),
        (grown(resident=300 * MIB, allocator_free=150 * MIB), "retained by the allocator", "150.0"),
        (grown(resident=300 * MIB, allocator_free=149 * MIB), "unknown", "neither"),
        (grown(allocator_free=300 * MIB), "settled", ""),
        (grown(blocks=600_000), "live objects grew", "600000 more blocks"),
        (grown(blocks=500_000), "settled", ""),
        (grown(allocator_used=9 * MIB), "live objects grew", "9.0 MiB more of the C allocator"),
        (grown(resident=9 * MIB, blocks=1000), "unknown", "1000 more blocks"),
    ],
)
def test_every_verdict(idle, kind, word):
    verdict = explain_retained(COLD, LOADED, idle)
    assert verdict.kind == kind
    assert word in verdict.reason


def test_missing_parts_are_never_taken_for_zero():
    def without(anatomy, *names):
        return replace(anatomy, **dict.fromkeys(names))

    high = grown(resident=300 * MIB, allocator_free=300 * MIB)
    parts = ("allocator_free",)
    verdict = explain_retained(without(COLD, *parts), LOADED, without(high, *parts))
    assert verdict.kind == "unknown" and "cannot be read" in verdict.reason
    assert "allocator_free" not in verdict.growth

    verdict = explain_retained(without(COLD, "resident"), LOADED, high)
    assert verdict.kind == "unknown" and verdict.given_back is None

    parts = ("resident", "handles", "tasks", "allocator_used", "allocator_free")
    readings = COLD, LOADED, grown(live_python=99 * MIB)
    verdict = explain_retained(*(without(reading, *parts) for reading in readings))
    assert verdict.kind == "live objects grew"


def test_growth_and_the_share_given_back():
    verdict = explain_retained(COLD, LOADED, grown(resident=100 * MIB, allocator_free=90 * MIB))
    assert verdict.given_back == 0.75
    assert verdict.growth["resident"] == 100 * MIB and verdict.growth["handles"] == 0
    assert explain_retained(COLD, COLD, COLD).given_back is None


def test_the_tolerances_can_be_set():
    idle = grown(live_python=2 * MIB, handles=2)
    assert explain_retained(COLD, LOADED, idle).kind == "settled"
    assert explain_retained(COLD, LOADED, idle, tolerance=MIB).kind == "live objects grew"
    assert explain_retained(COLD, LOADED, idle, more=1).kind == "handles grew"
    for wrong in ({"tolerance": -1}, {"more": -1}):
        with pytest.raises(ValueError):
            explain_retained(COLD, LOADED, idle, **wrong)


def test_a_planted_leak_of_objects_is_found():
    kept = []
    cold = memory_anatomy()
    kept.extend(bytes(50_000) for _ in range(400))
    loaded = memory_anatomy()
    del kept[200:]
    idle = memory_anatomy()
    assert loaded.live_python - cold.live_python > 19_000_000
    verdict = explain_retained(cold, loaded, idle, tolerance=3_000_000)
    assert verdict.kind == "live objects grew"
    assert 9_500_000 < verdict.growth["live_python"] < 12_000_000


def test_a_planted_leak_of_handles_is_found():
    cold = memory_anatomy()
    if cold.handles is None:
        pytest.skip("this system does not tell the number of handles")
    left_open = [os.open(os.devnull, os.O_RDONLY) for _ in range(30)]
    try:
        verdict = explain_retained(cold, cold, memory_anatomy(), tolerance=50 * MIB)
    finally:
        for handle in left_open:
            os.close(handle)
    assert verdict.kind == "handles grew"
    assert 25 <= verdict.growth["handles"] <= 40


def test_tasks_and_threads_are_counted():
    async def leak_tasks():
        cold = memory_anatomy()
        assert cold.tasks == 1
        tasks = [asyncio.create_task(asyncio.Event().wait()) for _ in range(20)]
        await asyncio.sleep(0)
        seen = memory_anatomy()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        return explain_retained(cold, cold, seen, tolerance=50 * MIB)

    verdict = asyncio.run(leak_tasks())
    assert verdict.kind == "live objects grew" and "20 more tasks" in verdict.reason

    before = memory_anatomy()
    assert before.tasks is None  # no loop here
    stop = threading.Event()
    waiting = [threading.Thread(target=stop.wait, args=(30,)) for _ in range(4)]
    for thread in waiting:
        thread.start()
    after = memory_anatomy()
    stop.set()
    for thread in waiting:
        thread.join()
    assert after.threads - before.threads == 4


def run_apart(code):
    """Run it in a process of its own: a mistake here ends the interpreter, not only a test."""
    done = subprocess.run(
        [sys.executable, "-X", "faulthandler", "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.split()


def test_reading_often_does_not_harm_the_free_lists_of_c_modules():
    code = """
import asyncio, gc
from velopt.measurement.retained_memory import memory_anatomy

async def wait_for_many():
    futures = [asyncio.get_running_loop().create_future() for _ in range(20)]
    tasks = [asyncio.create_task(asyncio.wait_for(future, 60)) for future in futures]
    await asyncio.sleep(0)
    memory_anatomy()
    for future in futures:
        future.set_result(1)
    await asyncio.gather(*tasks)
    memory_anatomy()

for _ in range(3):
    asyncio.run(wait_for_many())
    memory_anatomy()
gc.collect()
print("alive")
"""
    assert run_apart(code) == ["alive"]


@pytest.mark.parametrize(
    "half_made",
    [
        "tuple(memory_anatomy() for _ in range(3))",
        "list(memory_anatomy() for _ in range(3))",
        "list(zip([1, 2], (memory_anatomy() for _ in range(2)), [3, 4]))",
        "{n: memory_anatomy() for n in range(3)}",
        "frozenset((n, memory_anatomy()) for n in range(3))",
        "sorted(range(3), key=lambda n: memory_anatomy().live_python)",
    ],
)
def test_containers_that_are_still_being_filled(half_made):
    code = f"""
from velopt.measurement.retained_memory import memory_anatomy
print(len({half_made}))
"""
    assert run_apart(code) in (["2"], ["3"])


def test_other_threads_may_go_on_working():
    code = """
import datetime, threading
from velopt.measurement.retained_memory import memory_anatomy

stop, errors, rounds = threading.Event(), [], [0] * 5

def tuples():
    assert len(tuple(str(n) for n in range(25))) == 25

def dates():
    day = datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc)
    [day + datetime.timedelta(seconds=n) for n in range(50)]

def dicts():
    kept = {str(n): {"n": n, "parts": (n, [n])} for n in range(50)}
    while kept:
        kept.popitem()

def generators():
    started = [(m for m in range(n)) for n in range(1, 50)]
    assert [next(one) for one in started] == [0] * 49

def exceptions():
    for n in range(50):
        try:
            raise ValueError(n)
        except ValueError as error:
            assert error.args == (n,)

def work(place, job):
    try:
        while not stop.is_set():
            job()
            rounds[place] += 1
    except BaseException as error:
        errors.append((job.__name__, repr(error)))

jobs = [tuples, dates, dicts, generators, exceptions]
threads = [threading.Thread(target=work, args=pair) for pair in enumerate(jobs)]
for thread in threads:
    thread.start()
looks = 0
while (looks < 8 or min(rounds) == 0) and not errors:
    memory_anatomy()
    looks += 1
stop.set()
for thread in threads:
    thread.join()
print(len(errors), min(rounds) > 0, *errors)
"""
    assert run_apart(code) == ["0", "True"]


def test_no_code_of_the_program_runs_while_sizes_are_read():
    calls = []

    class Meta(type):
        def __eq__(cls, other):
            calls.append("eq")
            return NotImplemented

        def __hash__(cls):
            calls.append("hash")
            return 1

    class Touchy(metaclass=Meta):
        def __sizeof__(self):
            calls.append("sizeof")
            raise RuntimeError("no size")

        @property
        def __class__(self):
            calls.append("class")
            raise RuntimeError("no class")

        def __eq__(self, other):
            calls.append("equal")
            return False

        def __hash__(self):
            calls.append("key")
            return 1

    kept = [{Touchy(): Touchy()}, {Touchy()}, (Touchy(), [Touchy()])]
    calls.clear()
    memory_anatomy()
    assert calls == [] and len(kept) == 3


@pytest.mark.parametrize(
    "make",
    [
        lambda: [bytes(1000) for _ in range(3000)],
        lambda: {n: "x" * 1000 + str(n) for n in range(3000)},
        lambda: {"x" * 1000 + str(n) for n in range(3000)},
        lambda: [(n, bytes(1000)) for n in range(3000)],
        lambda: [((n, bytes(1000)), [n]) for n in range(3000)],
        lambda: [{"n": n, "body": bytearray(1000)} for n in range(3000)],
        lambda: {n: [bytes(1000)] for n in range(3000)},
    ],
)
def test_plain_objects_in_containers_are_counted(make):
    cold = memory_anatomy()
    kept = [make()]  # in a list, because the collector does not know a dict of plain values
    warm = memory_anatomy()
    assert 3_000_000 < warm.live_python - cold.live_python < 5_500_000
    assert warm.blocks - cold.blocks > 2_500
    assert len(kept[0]) == 3000


def test_nothing_is_held_after_a_reading_without_the_collector():
    # A tuple that is being filled must have one owner, or its maker gets a SystemError. Memory of a
    # cycle that a reading left behind would be a second one until the next collection.
    def step(n):
        if n in (3, 12, 24):
            _live_python()
        return n

    gc.disable()
    try:
        for _ in range(40):
            assert len(tuple(step(n) for n in range(25))) == 25
    finally:
        gc.enable()


def test_an_object_in_many_places_is_counted_once():
    shared = bytes(1_000_000)
    cold = memory_anatomy()
    kept = [shared, (shared, 1), {"a": shared}, {shared}]
    assert memory_anatomy().live_python - cold.live_python < 1_200_000
    assert len(kept) == 4


def test_what_cannot_be_sized_still_shows_in_the_blocks():
    class Holder:
        __slots__ = ("payload",)

    cold = memory_anatomy()
    kept = []
    for _ in range(3000):
        kept.append(Holder())
        kept[-1].payload = bytes(1000)
    warm = memory_anatomy()
    assert warm.live_python - cold.live_python < 1_000_000
    assert warm.blocks - cold.blocks > 5_900  # the holder and its payload


def test_garbage_is_counted():
    class Cycle:
        def __init__(self):
            self.me = self

    memory_anatomy()
    gc.disable()  # otherwise the collector may come first
    try:
        for _ in range(300):
            Cycle()
        assert memory_anatomy().garbage >= 300
    finally:
        gc.enable()


def test_resident_memory_is_read_where_the_system_has_it():
    resident = memory_anatomy().resident
    if sys.platform in ("win32", "linux"):
        assert MIB < resident < 2**40
    else:
        assert resident is None


RETENTION = """
from velopt.measurement.retained_memory import explain_retained, memory_anatomy
memory_anatomy()
cold = memory_anatomy()
blocks = [bytearray(60_000) for _ in range(1000)]
loaded = memory_anatomy()
pins = blocks[::100]
del blocks
idle = memory_anatomy()
verdict = explain_retained(cold, loaded, idle, tolerance=4 * 2**20)
print(verdict.kind)
"""


def test_memory_that_only_the_allocator_retains():
    if memory_anatomy().allocator_free is None:
        pytest.skip("needs glibc 2.33 or later")
    done = subprocess.run(
        [sys.executable, "-c", RETENTION], capture_output=True, text=True, timeout=60, check=False
    )
    assert done.stdout.strip() == "retained by the allocator", done.stderr


def test_resident_memory_alone_is_wrong_in_half_of_the_cases():
    processes = make_processes(40)
    usual, owners = (variant.run(processes) for variant in SUITE.variants)
    assert SUITE.equivalent(usual, owners)
    assert (usual.leaks_missed, usual.false_alarms) == (10, 10)
    assert (owners.leaks_missed, owners.false_alarms) == (0, 0)
    assert not looks_like_a_leak(None, 5)
