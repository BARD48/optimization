import random
import threading

import pytest

from velopt.concurrency.distinct_yield import DistinctYield, YieldVerdict, baseline


def explore(gate, contents, shape="/p/{n}"):
    """Fetch what is admitted. Returns the numbers fetched and the contents found."""
    fetched, found = [], set()
    for number, content in enumerate(contents):
        verdict = gate.admit(f"/p/{number}")
        assert verdict.shape.endswith(shape)
        if verdict.allowed:
            gate.record(verdict, content.encode())
            fetched.append(number)
            found.add(content)
    return fetched, found


def small(**options):
    return DistinctYield(**{"window": 10, "min_samples": 20, "probe_every": 1000, **options})


def test_a_repeating_family_closes_after_the_minimum_and_a_rich_one_does_not():
    gate = small()
    fetched, found = explore(gate, [f"c{n % 3}" for n in range(500)])
    assert fetched == list(range(20)) and len(found) == 3 == gate.distinct(":///p/{n}")
    assert gate.closed() == [":///p/{n}"]
    assert explore(small(), [f"c{n}" for n in range(500)])[0] == list(range(500))


def test_the_share_is_of_the_last_window_only():
    contents = [f"c{n}" for n in range(100)] + ["same"] * 100
    fetched, _ = explore(small(min_new_share=0.2), contents)
    # after 100 new ones, "same" is new once; fewer than 2 of 10 new closes it
    assert fetched == list(range(110))


def test_families_are_apart():
    gate = small()
    explore(gate, ["x"] * 100)
    assert gate.admit("/other/1").allowed and not gate.admit("/p/5").allowed


def test_every_nth_refusal_is_a_probe_and_old_content_leaves_it_closed():
    gate = small(probe_every=10)
    fetched, _ = explore(gate, ["x"] * 100)
    assert fetched == [*range(20), 29, 39, 49, 59, 69, 79, 89, 99]


def test_a_probe_with_new_content_opens_the_family_again():
    gate = small(probe_every=10)
    fetched, found = explore(gate, ["x"] * 25 + [f"n{n}" for n in range(100)])
    assert fetched[19:22] == [19, 29, 30] and fetched[-1] == 124 and len(found) == 1 + 96
    assert gate.closed() == []
    # it closes again only after a whole window without anything new
    assert explore(gate, ["x"] * 30)[0] == [*range(10), 19, 29]


def test_probe_after_a_time():
    now = [0.0]
    gate = small(probe_after=60.0, clock=lambda: now[0])
    explore(gate, ["x"] * 30)
    assert not gate.admit("/p/1").allowed
    now[0] = 61.0
    assert gate.admit("/p/2") == YieldVerdict(True, ":///p/{n}", probe=True)
    assert not gate.admit("/p/3").allowed


def test_items_in_flight_still_count_and_can_open_it():
    gate = small()
    flying = [gate.admit(f"/p/{n}") for n in range(40)]
    assert all(verdict.allowed for verdict in flying)
    for verdict in flying[:30]:
        gate.record(verdict, b"x")
    assert gate.closed()
    assert [gate.record(v, f"late{n}".encode()) for n, v in enumerate(flying[30:])] == [True] * 10
    assert gate.closed() == [] and gate.distinct(":///p/{n}") == 11


def test_a_full_digest_table_errs_towards_fetching():
    gate = small(max_digests=5)
    fetched, _ = explore(gate, [f"c{n % 8}" for n in range(300)])
    assert fetched == list(range(300)) and gate.distinct(":///p/{n}") == 5


def test_a_full_shape_table_errs_towards_fetching():
    gate = small(max_shapes=1)
    explore(gate, ["x"] * 30)
    for number in range(100):
        verdict = gate.admit(f"/other/{number}")
        assert verdict.allowed and gate.record(verdict, b"x")
    assert gate.shapes == 1


def test_a_late_family_loses_contents_that_a_fixed_quota_reaches():
    contents = ["notice"] * 40 + [f"n{n}" for n in range(20)]
    ours = explore(small(), contents)[1]
    usual = explore(baseline.FixedQuota(100), contents)[1]
    assert ours == {"notice"} and len(usual) == 21


def test_random_contents_are_found_like_without_a_gate_when_all_differ_enough():
    pick = random.Random(5)
    for _ in range(50):
        contents = [f"c{pick.randrange(10_000)}" for _ in range(300)]
        assert explore(small(), contents)[1] == set(contents)


def test_concurrent_callers():
    gate = small()

    def work():
        for number in range(500):
            verdict = gate.admit(f"/p/{number}")
            if verdict.allowed:
                gate.record(verdict, b"x")

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert gate.closed() and gate.distinct(":///p/{n}") == 1


@pytest.mark.parametrize(
    "options",
    [
        {"window": 0},
        {"window": 30, "min_samples": 20},
        {"min_new_share": 0},
        {"probe_every": 0},
        {"probe_after": 0},
        {"max_shapes": 0},
        {"max_digests": 0},
    ],
)
def test_wrong_limits(options):
    with pytest.raises(ValueError):
        small(**options)
    with pytest.raises(ValueError):
        baseline.FixedQuota(0)
