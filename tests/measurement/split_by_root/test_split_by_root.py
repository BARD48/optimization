import math
import random
import subprocess
import sys

import pytest

from velopt.measurement.split_by_root import assign_split, optimized, split_leaks
from velopt.measurement.split_by_root.baseline import random_split
from velopt.measurement.split_by_root.benchmark import SUITE

THREE = {"tune": 0.5, "check": 0.2, "test": 0.3}
ROOTS = [f"case {number}" for number in range(20_000)]


@pytest.mark.parametrize("shares", [{"tune": 0.8, "test": 0.2}, THREE, {"all": 1.0}])
def test_every_split_gets_about_its_share(shares):
    got = [assign_split(root, shares) for root in ROOTS]
    for name, share in shares.items():
        assert got.count(name) / len(got) == pytest.approx(share, abs=0.012)


def test_the_answer_is_the_same_in_another_process():
    code = (
        "import runpy, sys\n"
        "split = runpy.run_path(sys.argv[1])['assign_split']\n"
        "print(*(split(f'case {n}') for n in range(50)))"
    )
    done = subprocess.run(
        [sys.executable, "-c", code, optimized.__file__],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    assert done.stdout.split() == [assign_split(root) for root in ROOTS[:50]]


def test_known_answers_never_change():
    """If this fails, everybody's test sets have changed."""
    letters = {"tune": "u", "check": "c", "test": "e"}
    answers = "".join(letters[assign_split(f"q{n}", THREE)] for n in range(40))
    assert answers == "euuueuuuuucecueueuceueeeuuuueecueeueccuu"


def test_all_variants_of_a_root_stay_together():
    pick = random.Random(1)
    cases = [(root, n) for root in ROOTS[:500] for n in range(pick.randint(1, 40))]
    pick.shuffle(cases)
    assert split_leaks((root, assign_split(root)) for root, _ in cases) == {}


def test_adding_cases_moves_nothing():
    first = {root: assign_split(root) for root in ROOTS[:1000]}
    more = {root: assign_split(root) for root in reversed(ROOTS)}
    assert all(more[root] == split for root, split in first.items())
    # The usual way moves cases, although its seed is fixed.
    before, after = random_split(ROOTS[:1000]), random_split(ROOTS[:1100])
    assert any(after[root] != split for root, split in before.items())


def test_changed_shares_move_roots_only_across_the_moved_border():
    wider = {"tune": 0.6, "check": 0.1, "test": 0.3}
    moves = {(assign_split(root, THREE), assign_split(root, wider)) for root in ROOTS[:3000]}
    assert moves == {("tune", "tune"), ("check", "tune"), ("check", "check"), ("test", "test")}


def test_a_salt_gives_an_independent_split():
    both = [(assign_split(root), assign_split(root, salt="second")) for root in ROOTS]
    share = sum(pair == ("test", "test") for pair in both) / len(both)
    assert share == pytest.approx(0.2 * 0.2, abs=0.01)
    # A salt cannot be confused with the beginning of a root.
    alike = [
        assign_split("ab" + root, THREE) == assign_split(root, THREE, salt="ab") for root in ROOTS
    ]
    assert 0.3 < sum(alike) / len(alike) < 0.5


def test_leaks_are_named():
    assigned = [("a", "tune"), ("b", "test"), ("a", "test"), ("a", "tune"), ("b", "test")]
    assert split_leaks(assigned) == {"a": ("test", "tune")}
    assert split_leaks([]) == {}


@pytest.mark.parametrize("root", ["x", "ünï 🙂", "\ud800", " ", "a" * 100_000])
def test_any_text_is_a_root(root):
    assert assign_split(root) in ("tune", "test")


@pytest.mark.parametrize("root", [None, 1, b"x", 1.5])
def test_other_types_are_refused(root):
    with pytest.raises(TypeError, match="a root is a string"):
        assign_split(root)


@pytest.mark.parametrize(
    "shares",
    [{}, {"a": 0.5, "b": 0.4}, {"a": 1.0, "b": 0.0}, {"a": 1.5, "b": -0.5}, {"a": math.nan}],
)
def test_impossible_shares_are_refused(shares):
    with pytest.raises(ValueError, match="shares"):
        assign_split("x", shares)


def test_an_empty_root_is_refused():
    with pytest.raises(ValueError, match="without a root"):
        assign_split("")


def test_shares_that_add_up_with_rounding_errors():
    tenth = {str(n): 0.1 for n in range(10)}
    assert {assign_split(root, tenth) for root in ROOTS[:1000]} == set(tenth)


def test_the_benchmark_shows_leaks_only_for_the_random_split():
    cases = SUITE.datasets["small"]()
    shuffled, rooted = (variant.run(cases) for variant in SUITE.variants)
    assert SUITE.equivalent(shuffled, rooted)
    assert shuffled.leaks > 0 and shuffled.moved > 0
    assert (rooted.leaks, rooted.moved) == (0, 0)
