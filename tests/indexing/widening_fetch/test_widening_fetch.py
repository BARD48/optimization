import random
from bisect import bisect_right

import pytest

from velopt.indexing.widening_fetch import baseline, first_k_matching


class Source:
    """(rank, id) rows in order. Pages may be shorter than asked for, even empty."""

    def __init__(self, rows, pick=None):
        self.rows = sorted(rows)
        self.pick = pick
        self.limits = []
        self.seen = []

    def fetch(self, after, limit):
        self.limits.append(limit)
        start = 0 if after is None else bisect_right(self.rows, after)
        size = limit if self.pick is None else self.pick.randrange(limit + 1)
        rows = self.rows[start : start + size]
        self.seen += rows
        if start + size >= len(self.rows):
            return rows, None
        return rows, rows[-1] if rows else (after or (-1, -1))


def test_the_result_is_that_of_filtering_everything():
    pick = random.Random(18)
    for _ in range(300):
        rows = [(pick.randrange(4), number) for number in range(pick.randrange(60))]
        wanted = set(pick.sample(rows, pick.randint(0, len(rows))))
        k = pick.randrange(12)
        source = Source(rows, pick if pick.random() < 0.5 else None)
        found = first_k_matching(
            source.fetch,
            wanted.__contains__,
            k,
            first=pick.choice([None, 1, 7]),
            growth=pick.choice([1, 1.5, 3]),
        )
        full = baseline.filter_everything(Source(rows).fetch, wanted.__contains__, k)
        assert found.items == full.items == sorted(wanted)[:k]
        assert found.ending == full.ending == ("enough" if len(wanted) >= k else "exhausted")
        assert len(source.seen) == len(set(source.seen)) == found.fetched
        assert found.fetches == len(source.limits)


def test_pages_grow_and_stop_at_the_cap():
    source = Source([(0, number) for number in range(1000)])
    found = first_k_matching(source.fetch, lambda row: False, 5, cap=100)
    assert source.limits == [5, 10, 20, 40, 25]
    assert (found.items, found.ending, found.fetched, found.fetches) == ([], "capped", 100, 5)


def test_a_capped_answer_holds_the_right_first_items():
    source = Source([(0, number) for number in range(1000)])
    found = first_k_matching(source.fetch, lambda row: row[1] % 10 == 0, 5, cap=25)
    assert found.items == [(0, 0), (0, 10), (0, 20)] and found.ending == "capped"
    assert source.limits == [5, 10, 10]


def test_enough_or_exhausted_wins_when_the_cap_is_reached_at_the_same_time():
    rows = [(0, number) for number in range(10)]
    assert first_k_matching(Source(rows).fetch, lambda _: True, 10, cap=10).ending == "enough"
    assert first_k_matching(Source(rows).fetch, lambda _: False, 10, cap=10).ending == "exhausted"
    assert first_k_matching(Source(rows).fetch, lambda _: False, 9, cap=9).ending == "capped"


def test_a_source_that_never_answers_ends_at_the_cap():
    calls = []

    def empty(after, limit):
        calls.append(limit)
        return [], "go on"

    assert first_k_matching(empty, bool, 1, growth=1, cap=50).ending == "capped"
    assert len(calls) == 50


def test_nothing_wanted_asks_nothing():
    found = first_k_matching(lambda *_: pytest.fail("fetched"), bool, 0)
    assert (found.items, found.ending, found.fetches) == ([], "enough", 0)


@pytest.mark.parametrize(
    "options",
    [
        {"k": -1},
        {"k": 1, "first": 0},
        {"k": 1, "growth": 0.5},
        {"k": 1, "growth": float("nan")},
        {"k": 1, "cap": 0},
    ],
)
def test_impossible_numbers_are_refused(options):
    with pytest.raises(ValueError, match="at least"):
        first_k_matching(lambda *_: pytest.fail("fetched"), bool, **options)


def test_a_page_that_is_too_long_is_refused():
    with pytest.raises(ValueError, match="returned 3 rows, 2 were"):
        first_k_matching(lambda after, limit: ([1] * (limit + 1), None), bool, 2)
