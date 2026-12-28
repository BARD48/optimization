import math
import random
from operator import itemgetter

import pytest

from velopt.indexing.boundary_ties import baseline, benchmark, top_k_with_ties

BY = {"score": itemgetter(0), "key": itemgetter(1)}


def shuffled(rows, pick):
    """Ordered by score, with the equal ones in random order."""
    rows = list(rows)
    pick.shuffle(rows)
    return sorted(rows, key=lambda row: -row[0])


def test_the_answer_does_not_depend_on_the_order_of_ties():
    pick = random.Random(1)
    for _ in range(150):
        rows = [(pick.randrange(6), number) for number in range(pick.randrange(25))]
        k = pick.randrange(12)
        expected = baseline.order_everything(rows, k, **BY).rows
        for _ in range(4):
            found = top_k_with_ties(iter(shuffled(rows, pick)), k, **BY)
            assert found.rows == expected and found.complete
            assert found.boundary == (expected[-1][0] if expected else None)


def test_a_plain_cut_does_depend_on_it():
    outcome = benchmark.SUITE.variants[0].run(benchmark.make(500))
    assert benchmark.SUITE.observe(outcome)["different_answers"] > 1
    outcome = benchmark.SUITE.variants[2].run(benchmark.make(500))
    assert benchmark.SUITE.observe(outcome)["different_answers"] == 1


def counted(rows, log):
    for row in rows:
        log.append(row)
        yield row


@pytest.mark.parametrize(
    ("scores", "k", "read"),
    [
        ([5, 4, 3, 2, 1], 2, 3),  # one more row shows that there is no tie
        ([5, 4, 4, 4, 1, 0], 2, 5),
        ([5, 4, 4], 2, 3),
        ([5, 4], 2, 2),
        ([5], 3, 1),
        ([], 3, 0),
        ([5, 4], 0, 0),
        ([5, 5, 4, 3], 3, 4),
    ],
)
def test_no_more_is_read_than_necessary(scores, k, read):
    log = []
    rows = [(score, number) for number, score in enumerate(scores)]
    found = top_k_with_ties(counted(rows, log), k, **BY)
    assert len(log) == found.read == read
    assert found.rows == rows[:k] and found.complete


@pytest.mark.parametrize(("ties", "complete"), [(3, True), (4, True), (5, False), (50, False)])
def test_the_limit_is_reported_when_it_is_reached(ties, complete):
    """Two rows are above the tie, k is 3, so 1 + 3 of the ties may be kept."""
    log = []
    rows = [(9, 0), (8, 1), *((7, 100 - n) for n in range(ties)), (1, 200)]
    found = top_k_with_ties(counted(rows, log), 3, **BY, max_extra=3)
    assert found.complete is complete
    assert found.rows[:2] == [(9, 0), (8, 1)] and found.rows[2][0] == 7
    assert len(log) <= 3 + 3 + 1
    if complete:
        assert found.rows[2] == (7, 100 - ties + 1)


def test_without_extra_rows_a_tie_is_still_noticed():
    assert top_k_with_ties([(2, 1), (1, 2)], 1, **BY, max_extra=0).complete
    assert not top_k_with_ties([(2, 1), (2, 2)], 1, **BY, max_extra=0).complete


@pytest.mark.parametrize("at", [0, 1, 2, 3])
def test_nan_is_refused_wherever_it_is_met(at):
    scores = [3.0, 2.0, 2.0, 2.0]
    scores[at] = math.nan
    with pytest.raises(ValueError, match=f"row {at + 1} has the score NaN"):
        top_k_with_ties([(score, n) for n, score in enumerate(scores)], 2, **BY)


def test_a_source_in_the_wrong_order_is_noticed():
    with pytest.raises(ValueError, match="row 3 has a higher score"):
        top_k_with_ties([(3, 0), (1, 1), (2, 2)], 2, **BY)


def test_a_key_that_is_not_unique_is_refused():
    with pytest.raises(ValueError, match="the key 'a'"):
        top_k_with_ties([(2, "a"), (1, "b"), (1, "a"), (1, "a")], 2, **BY)
    assert top_k_with_ties([(2, "a"), (1, "a")], 2, **BY).rows == [(2, "a"), (1, "a")]


def test_infinite_scores_and_signed_zeros_are_ordinary():
    rows = [(math.inf, 2), (math.inf, 1), (0.0, 4), (-0.0, 3), (-math.inf, 6), (-math.inf, 5)]
    assert top_k_with_ties(rows, 1, **BY).rows == [(math.inf, 1)]
    assert top_k_with_ties(rows, 3, **BY).rows[2] == (-0.0, 3)
    assert top_k_with_ties(rows, 5, **BY).rows[4] == (-math.inf, 5)


def test_rows_themselves_are_never_compared():
    rows = [{"score": 1, "id": n} for n in (3, 1, 2)]
    found = top_k_with_ties(rows, 2, score=itemgetter("score"), key=itemgetter("id"))
    assert [row["id"] for row in found.rows] == [1, 2]


def test_errors_and_impossible_numbers():
    def broken():
        yield (1, 1)
        raise OSError("connection lost")

    with pytest.raises(OSError, match="connection lost"):
        top_k_with_ties(broken(), 1, **BY)
    for options in ({"k": -1}, {"k": 1, "max_extra": -1}):
        with pytest.raises(ValueError, match="negative"):
            top_k_with_ties([], **options, **BY)
