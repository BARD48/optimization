import random

import pytest

from velopt.concurrency.plateau_stop import PlateauStop, baseline


def follow(counts, **options):
    """Versions are round numbers, with the given failure counts."""
    return PlateauStop(**options).run(0, lambda v: v + 1, lambda v: counts[v])


def test_it_stops_after_patience_rounds_without_a_new_low():
    result = follow([9, 5, 6, 7, 5, 1], patience=3)
    assert (result.best, result.failures, result.best_round) == (1, 5, 1)
    assert (result.rounds, result.reason) == (4, "plateau")


def test_a_tie_keeps_the_earlier_version():
    assert follow([3, 2, 2, 2], patience=2).best_round == 1


def test_no_failures_ends_at_once():
    def never(version):
        raise AssertionError("no repair is needed")

    result = PlateauStop().run("ok", never, lambda v: 0)
    assert (result.rounds, result.reason, result.best) == (0, "no failures", "ok")
    assert follow([2, 1, 0]).reason == "no failures"


def test_the_round_limit():
    result = follow([5, 4, 3, 2], max_rounds=2, patience=5)
    assert (result.reason, result.failures, result.rounds) == ("round limit", 3, 2)


def test_the_best_version_survives_repairs_in_place():
    counts = iter([3, 1, 2, 2])
    result = PlateauStop(patience=2).run(
        [], lambda v: v.append(len(v)) or v, lambda v: next(counts)
    )
    assert result.best == [0]


@pytest.mark.parametrize("seed", range(5))
def test_while_the_count_falls_it_gives_what_fixed_rounds_give(seed):
    pick = random.Random(seed)
    counts = sorted(pick.sample(range(100), 10), reverse=True)
    ours = follow(counts, patience=1, max_rounds=9)
    usual = baseline.fixed_rounds(0, lambda v: v + 1, lambda v: counts[v], rounds=9)
    assert (ours.best, ours.failures, ours.rounds) == (usual.best, usual.failures, usual.rounds)


def test_errors_and_wrong_arguments():
    with pytest.raises(ValueError):
        PlateauStop(patience=0)
    with pytest.raises(ValueError):
        PlateauStop(max_rounds=-1)
    with pytest.raises(ValueError, match="cannot be"):
        PlateauStop().run(0, lambda v: v, lambda v: -1)
    with pytest.raises(OSError):
        PlateauStop().run(0, lambda v: (_ for _ in ()).throw(OSError()), lambda v: 1)
