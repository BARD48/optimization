import math
import random
import subprocess
import sys
import threading

import pytest

from velopt.caching.key_affinity_routing import (
    AffinityRouter,
    NoReplica,
    baseline,
    optimized,
)

NAMES = ["a", "b", "c", "d", "e"]
KEYS = [f"key-{n}" for n in range(2000)]


def first(router, key):
    return router.ranking(key)[0]


def test_one_key_goes_to_one_replica_while_round_robin_moves_it():
    router, usual = AffinityRouter(NAMES), baseline.RoundRobin(NAMES)
    seen, turns = set(), set()
    for _ in range(10):
        with router.route("k") as route, usual.route("k") as other:
            assert route.preferred
            seen.add(route.replica)
            turns.add(other.replica)
    assert len(seen) == 1 and turns == set(NAMES)


def test_keys_are_spread_and_few_move_when_a_replica_comes_or_goes():
    router = AffinityRouter(NAMES)
    before = {key: first(router, key) for key in KEYS}
    for name in NAMES:
        assert 300 < sum(v == name for v in before.values()) < 500
    router.set_replicas([*NAMES, "f"])
    moved = [key for key in KEYS if first(router, key) != before[key]]
    assert all(first(router, key) == "f" for key in moved)
    assert len(moved) / len(KEYS) == pytest.approx(1 / 6, abs=0.04)
    router.set_replicas(NAMES[1:])
    moved = [key for key in KEYS if first(router, key) != before[key]]
    assert moved == [key for key in KEYS if before[key] == "a"]


def test_no_replica_goes_above_the_bound():
    router, pick, open_ = AffinityRouter(NAMES, load_factor=1.25), random.Random(3), []
    for _ in range(3000):
        if open_ and pick.random() < 0.45:
            router.release(open_.pop(pick.randrange(len(open_))))
        else:
            total = sum(router.running().values())
            route = router.acquire(pick.choice(("hot", "hot", pick.choice(KEYS))))
            open_.append(route)
            assert router.running()[route.replica] <= math.ceil(1.25 * (total + 1) / 5)


def test_a_full_or_failed_first_choice_falls_back():
    router = AffinityRouter(NAMES, load_factor=1)
    a, b = router.acquire("k"), router.acquire("k")
    assert a.preferred and not b.preferred and a.replica != b.replica
    ranking = router.ranking("k")
    with router.route("k", exclude=ranking[:4]) as route:
        assert route.replica == ranking[4]
    with pytest.raises(NoReplica), router.route("k", exclude=NAMES):
        pass
    router.set_replicas([])
    router.release(a)
    with pytest.raises(NoReplica):
        router.acquire("k")


def test_other_processes_choose_the_same():
    script = (
        "import importlib.util, sys\n"
        "spec = importlib.util.spec_from_file_location('m', sys.argv[1])\n"
        "m = importlib.util.module_from_spec(spec); sys.modules['m'] = m\n"
        "spec.loader.exec_module(m)\n"
        "r = m.AffinityRouter('abcde')\n"
        "print(''.join(r.ranking('key-%d' % n)[0] for n in range(50)))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", script, optimized.__file__],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    router = AffinityRouter(NAMES)
    assert done.stdout.strip() == "".join(first(router, f"key-{n}") for n in range(50))
    assert router.ranking(b"key-1") == router.ranking("key-1")


def test_counts_return_to_zero_under_concurrency_and_errors():
    router = AffinityRouter(NAMES)

    def work():
        for key in KEYS[:200]:
            with router.route(key):
                pass

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    with pytest.raises(OSError), router.route("k"):
        raise OSError
    assert set(router.running().values()) == {0}


@pytest.mark.parametrize("factor", [0.9, math.inf, math.nan])
def test_wrong_load_factor(factor):
    with pytest.raises(ValueError):
        AffinityRouter(NAMES, load_factor=factor)
    with pytest.raises(NoReplica), baseline.RoundRobin([]).route("k"):
        pass
