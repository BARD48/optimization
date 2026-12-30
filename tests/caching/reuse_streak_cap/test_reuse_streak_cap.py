import threading

import pytest

from velopt.caching.reuse_streak_cap import ReuseChain, baseline


def full(source):
    return list(source)


def lossy(previous, source):
    return [*previous[1:], source[-1]]


def sources(count):
    return [list(range(n)) for n in range(1, count + 1)]


def test_the_streak_is_capped_and_only_a_full_run_resets_it():
    chain = ReuseChain(full, lossy, max_reuses=3)
    answers = [chain.get("k", source) for source in sources(9)]
    assert [a.reason for a in answers] == [
        "first", "reused", "reused", "reused", "streak", "reused", "reused", "reused", "streak"
    ]  # fmt: skip
    assert [a.reuses for a in answers[:5]] == [0, 1, 2, 3, 0]
    assert answers[4].value == list(range(5))


def test_it_drifts_less_than_always_reusing():
    ours, usual = ReuseChain(full, lossy, max_reuses=3), baseline.AlwaysReuse(full, lossy)
    for source in sources(40):
        mine, theirs = ours.get("k", source), usual.get("k", source)
        assert len(source) - len(mine.value) <= 3
    assert len(theirs.value) == 1 and not theirs.full_run


def test_a_failed_check_and_an_old_base_lead_to_the_source():
    now = [0.0]
    chain = ReuseChain(
        full, lambda old, new: None if len(new) == 3 else old, max_age=10, clock=lambda: now[0]
    )
    assert chain.get("k", [1]).reason == "first"
    assert chain.get("k", [1, 2]).reason == "reused"
    assert chain.get("k", [1, 2, 3]).reason == "check failed"
    now[0] = 10
    assert chain.get("k", [4]).reason == "age"


def test_zero_reuses_always_computes():
    chain = ReuseChain(full, lossy, max_reuses=0)
    chain.get("k", [1])
    assert chain.get("k", [1, 2]).value == [1, 2]


def test_chains_are_apart_and_bounded():
    chain = ReuseChain(full, lossy, max_chains=2)
    chain.get("a", [1])
    chain.get("b", [1])
    assert not chain.get("a", [1]).full_run
    chain.get("c", [1])
    assert chain.get("b", [1]).reason == "first"
    chain.forget("b")
    assert chain.get("b", [1]).reason == "first"


def test_a_failure_leaves_the_chain_as_it_was():
    def broken(previous, source):
        raise OSError

    chain = ReuseChain(full, broken)
    chain.get("k", [1])
    for _ in range(2):
        with pytest.raises(OSError):
            chain.get("k", [2])
    failing = ReuseChain(lambda s: 1 / 0, lossy)
    with pytest.raises(ZeroDivisionError):
        failing.get("k", [1])


def test_concurrent_callers_of_one_chain_are_counted_once_each():
    chain = ReuseChain(lambda s: 0, lambda old, s: old + 1, max_reuses=10_000)
    threads = [
        threading.Thread(target=lambda: [chain.get("k", None) for _ in range(100)])
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert chain.get("k", None).value == 400


@pytest.mark.parametrize("options", [{"max_reuses": -1}, {"max_age": 0}, {"max_chains": 0}])
def test_wrong_arguments(options):
    with pytest.raises(ValueError):
        ReuseChain(full, lossy, **options)
