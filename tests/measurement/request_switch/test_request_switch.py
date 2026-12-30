import asyncio
import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.measurement.request_switch import Switchable
from velopt.measurement.request_switch.baseline import SeparateBuilds
from velopt.measurement.request_switch.benchmark import SUITE


def make():
    return Switchable("size", {"small": 1, "large": 100}, default="small")


def test_the_choice_holds_for_the_block_only():
    switch = make()
    assert switch.current() == 1 and switch.chosen == "small"
    with switch.use("large") as used:
        assert used == "large" and switch.current() == 100
    assert switch.current() == 1


@pytest.mark.parametrize(
    ("wanted", "unknown"), [(None, 0), ("small", 0), ("Large", 1), ("", 1), ("huge", 1)]
)
def test_an_unknown_name_gives_the_default(wanted, unknown):
    switch = make()
    with switch.use(wanted) as used:
        assert used == "small" and switch.current() == 1
    assert switch.unknown == unknown and switch.counts() == {"small": 1, "large": 0}


def test_a_nested_choice_ends_with_its_block():
    switch = make()
    with switch.use("large"):
        with switch.use("small"):
            assert switch.current() == 1
        assert switch.current() == 100


def test_an_error_puts_the_old_choice_back():
    switch = make()
    with pytest.raises(KeyError), switch.use("large"):
        raise KeyError("x")
    assert switch.chosen == "small" and switch.counts()["large"] == 1


def test_concurrent_requests_do_not_see_each_other():
    switch, pick = make(), random.Random(1)

    async def deep(expected):
        for _ in range(pick.randrange(5)):
            await asyncio.sleep(0)
            assert switch.chosen == expected

    async def request(wanted):
        with switch.use(wanted) as used:
            await deep(used)
            await asyncio.gather(*(asyncio.create_task(deep(used)) for _ in range(2)))
            assert await asyncio.to_thread(switch.current) == switch.current()
            return used

    async def run():
        wanted = [pick.choice(("small", "large")) for _ in range(100)]
        assert await asyncio.gather(*map(request, wanted)) == wanted
        assert switch.chosen == "small"
        return wanted

    wanted = asyncio.run(asyncio.wait_for(run(), 30))
    assert switch.counts() == {name: wanted.count(name) for name in ("small", "large")}


def test_threads_do_not_see_each_other():
    switch, together = make(), threading.Barrier(8, timeout=30)

    def request(number):
        name = ("small", "large")[number % 2]
        with switch.use(name):
            together.wait()  # all eight are inside at the same time
            return switch.chosen == name

    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(request, range(8)))
    assert switch.counts() == {"small": 4, "large": 4}


def test_a_plain_thread_does_not_inherit_the_choice():
    switch, seen = make(), []
    with switch.use("large"):
        thread = threading.Thread(target=lambda: seen.append(switch.chosen))
        thread.start()
        thread.join(30)
    assert seen == ["small"]


def test_two_switches_are_independent():
    one, two = make(), make()
    with one.use("large"):
        assert one.chosen == "large" and two.chosen == "small"


def test_shares():
    switch = make()
    assert switch.shares() == {"small": 0.0, "large": 0.0}
    for name in ("small", "large", "large", None):
        with switch.use(name):
            pass
    assert switch.shares() == {"small": 0.5, "large": 0.5}
    assert sum(switch.counts().values()) == 4


def test_counts_are_exact_under_threads():
    switch = make()

    def many(_):
        for _ in range(500):
            with switch.use("large"):
                pass

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(many, range(8)))
    assert switch.counts()["large"] == 4000


def test_a_variant_may_be_anything_also_none():
    switch = Switchable("x", {"off": None, "on": print}, default="off")
    assert switch.current() is None
    with switch.use("on"):
        assert switch.current() is print


def test_the_default_must_be_a_variant():
    with pytest.raises(ValueError, match="default"):
        Switchable("x", {"a": 1}, default="b")


def test_two_builds_differ_in_more_than_the_variant():
    builds = SeparateBuilds(lambda value: [value], {"a": 1, "b": 2})
    assert builds.program("a") is not builds.program("b") and builds.program("b") == [2]
    plan = SUITE.datasets["small"]()
    separate, switched = (variant.run(plan) for variant in SUITE.variants)
    assert SUITE.equivalent(separate, switched)
    assert separate.unequal_loads > 0 and switched.unequal_loads == 0
