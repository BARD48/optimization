import base64
import json
import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.merged_feed import (
    FeedSource,
    FeedTokenError,
    MergedFeed,
    SourceUnavailable,
)
from velopt.database.merged_feed.baseline import fetch_page
from velopt.database.merged_feed.benchmark import SUITE
from velopt.database.merged_feed.example import table_source


class Rows:
    """A list as a source. ``down`` makes the next call fail."""

    def __init__(self, *rows):
        self.rows, self.down, self.asked = list(rows), None, []

    def fetch(self, filters, after, limit, descending):
        self.asked.append((after, limit))
        if self.down:
            error, self.down = self.down, None
            raise error
        found = sorted(self.rows, key=lambda row: row[:2], reverse=descending)
        if "kind" in filters:
            found = [row for row in found if row[2] == filters["kind"]]
        if after is not None:
            found = [r for r in found if (r[:2] < after if descending else r[:2] > after)]
        return found[:limit]


def make_feed(sources, **options):
    return MergedFeed({name: FeedSource(rows.fetch) for name, rows in sources.items()}, **options)


def walk(feed, size, filters=None, between=lambda number: None):
    token, number, seen = None, 0, []
    while True:
        page = feed.page(filters, size=size, token=token)
        assert len(page.entries) <= size
        seen += [(e.source, e.time, e.key, e.value) for e in page.entries]
        if page.next is None:
            return seen
        token, number = page.next, number + 1
        assert number < 10_000
        between(number)


def full_sort(sources, descending, filters=None):
    rows = [
        (name, *row)
        for name, source in sources.items()
        for row in source.rows
        if not filters or row[2] == filters["kind"]
    ]
    return sorted(rows, key=lambda r: (r[1], r[0], r[2]), reverse=descending)


def random_sources(draw, times=8):
    return {
        name: Rows(
            *((draw.randrange(times), key, draw.choice("xy")) for key in range(draw.randrange(15)))
        )
        for name in "abc"[: draw.randint(1, 3)]
    }


def test_every_walk_equals_a_full_sort():
    draw = random.Random(1)
    for _ in range(600):
        sources = random_sources(draw)
        descending, size = draw.random() < 0.5, draw.randint(1, 8)
        filters = {"kind": "x"} if draw.random() < 0.3 else None
        feed = make_feed(sources, descending=descending)
        assert walk(feed, size, filters) == full_sort(sources, descending, filters)
        assert all(limit == size + 1 for s in sources.values() for _, limit in s.asked)


@pytest.mark.parametrize("descending", [True, False])
def test_sqlite_tables_and_equal_times_across_them(descending):
    draw = random.Random(2)
    with closing(sqlite3.connect(":memory:")) as connection:
        rows = {}
        for table in ("one", "two", "three"):
            connection.execute(
                f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, at TEXT, owner TEXT, note TEXT)"
            )
            rows[table] = [(f"0{draw.randrange(5)}", n, "ada", f"{table}{n}") for n in range(30)]
            connection.executemany(
                f"INSERT INTO {table} (at, id, owner, note) VALUES (?, ?, ?, ?)", rows[table]
            )
        feed = MergedFeed({t: table_source(connection, t) for t in rows}, descending=descending)
        expected = sorted(
            ((t, at, n, note) for t, all_ in rows.items() for at, n, _, note in all_),
            key=lambda r: (r[1], r[0], r[2]),
            reverse=descending,
        )
        for size in (1, 2, 7, 90, 200):
            assert walk(feed, size, {"owner": "ada"}) == expected
        assert walk(feed, 5, {"owner": "bob"}) == []


def inserting(draw, sources):
    """Adds an entry with a new key, from 100 on, to some source after each of 12 pages."""

    def insert(number):
        if number <= 12:
            source = sources[draw.choice(list(sources))]
            source.rows.append((draw.randrange(10), 99 + number, "x"))

    return insert


@pytest.mark.parametrize("descending", [True, False])
def test_inserts_between_pages_never_repeat_or_lose(descending):
    draw = random.Random(3)
    for _ in range(300):
        sources = random_sources(draw)
        before = full_sort(sources, descending)
        size = draw.randint(1, 4)
        feed = make_feed(sources, descending=descending)
        insert = inserting(draw, sources)

        seen = walk(feed, size, between=insert)
        assert len(seen) == len(set(seen))
        assert [entry for entry in seen if entry[2] < 100] == before


def test_a_source_that_fails_for_a_page_loses_nothing():
    draw = random.Random(4)
    for _ in range(400):
        sources = random_sources(draw)
        failing = draw.choice(list(sources))
        when = draw.randrange(4)
        size = draw.randint(1, 5)
        feed = make_feed(sources)
        token, seen, number, incomplete = None, [], 0, 0
        while True:
            if number == when:
                sources[failing].down = SourceUnavailable()
            page = feed.page(size=size, token=token)
            if not page.complete:
                incomplete += 1
                assert page.missing == (failing,) and page.next is not None
                assert all(e.source != failing for e in page.entries)
            seen += [(e.source, e.time, e.key, e.value) for e in page.entries]
            if page.next is None:
                break
            token, number = page.next, number + 1
        assert sorted(seen) == sorted(full_sort(sources, True))
        assert incomplete == (1 if number >= when else 0)


def test_all_sources_down_then_back():
    sources = {"a": Rows((1, 1, "x"))}
    feed = make_feed(sources)
    sources["a"].down = ConnectionError()
    page = feed.page(size=3)
    assert (page.entries, page.missing, page.complete) == ([], ("a",), False)
    assert [e.time for e in feed.page(size=3, token=page.next).entries] == [1]


def test_other_errors_are_passed_on():
    sources = {"a": Rows()}
    sources["a"].down = KeyError("a bug")
    with pytest.raises(KeyError):
        make_feed(sources).page(size=3)


def test_late_arrivals_newest_first():
    a, b = Rows((9, 1, "x"), (5, 2, "x")), Rows((7, 1, "x"), (4, 2, "x"))
    feed = make_feed({"a": a, "b": b})
    first = feed.page(size=2)
    assert [e.time for e in first.entries] == [9, 7]
    a.rows += [(10, 3, "x"), (8, 4, "x")]  # new above the place of "a", and late but below it
    rest = feed.page(size=9, token=first.next)
    assert [e.time for e in rest.entries] == [8, 5, 4]  # 8 is out of order, 10 is not shown


def test_late_arrivals_oldest_first_and_a_source_without_a_place():
    a, b = Rows((2, 1, "x"), (6, 2, "x")), Rows()
    feed = make_feed({"a": a, "b": b}, descending=False)
    first = feed.page(size=1)
    a.rows.append((1, 3, "x"))  # older than the place of "a": not in this walk
    b.rows.append((0, 1, "x"))  # "b" has no place yet: still to come
    assert [e.time for e in feed.page(size=9, token=first.next).entries] == [0, 6]


def test_a_source_that_cannot_match_is_not_asked():
    a, b = Rows((1, 1, "x")), Rows((2, 1, "x"))
    feed = MergedFeed(
        {
            "a": FeedSource(a.fetch),
            "b": FeedSource(b.fetch, matches=lambda filters: filters.get("kind") != "x"),
        }
    )
    page = feed.page({"kind": "x"}, size=5)
    assert [e.source for e in page.entries] == ["a"] and page.complete and b.asked == []


def test_tokens_of_another_list_are_refused():
    sources = {"a": Rows((1, 1, "x"), (2, 2, "x")), "b": Rows()}
    feed = make_feed(sources)
    token = feed.page({"kind": "x"}, size=1).next
    assert feed.page({"kind": "x"}, size=1, token=token).entries
    for other, filters in (
        (feed, {"kind": "y"}),
        (feed, None),
        (make_feed({"a": sources["a"]}), {"kind": "x"}),
        (make_feed({"a": sources["a"], "c": sources["b"]}), {"kind": "x"}),
        (make_feed(sources, descending=False), {"kind": "x"}),
    ):
        with pytest.raises(FeedTokenError):
            other.page(filters, size=1, token=token)


def test_damaged_tokens_are_refused():
    feed = make_feed({"a": Rows((1, 1, "x"), (2, 2, "x"))})
    token = feed.page(size=1).next
    good = json.loads(base64.urlsafe_b64decode(token))

    def packed(body):
        return base64.urlsafe_b64encode(json.dumps(body).encode()).decode()

    bad = ["", "!!!", token[:-5], "x" * 200_000, packed([1]), packed({"of": good["of"]})]
    for places in (7, {"z": [1, 1]}, {"a": [1]}, {"a": [None, 1]}, {"a": [True, 1]}, {"a": 3}):
        bad.append(packed({"of": good["of"], "at": places}))
    bad.append(packed({"of": good["of"], "at": {"a": [float("nan"), 1]}}))
    for value in bad:
        with pytest.raises(FeedTokenError):
            feed.page(size=1, token=value)


@pytest.mark.parametrize(
    "rows",
    [
        [(1, 1, "x"), (2, 2, "x")],  # wrong order for newest first
        [(1, 1, "x"), (1, 1, "x")],
        [(3, 1, "x"), (2, 2, "x"), (1, 3, "x")],  # more than asked for
        [(None, 1, "x")],
        [(float("nan"), 1, "x")],
    ],
)
def test_a_source_that_breaks_its_contract_is_refused(rows):
    with pytest.raises(ValueError):
        MergedFeed({"a": FeedSource(lambda *_: rows)}).page(size=1)


def test_a_source_that_ignores_the_place_is_refused():
    feed = MergedFeed({"a": FeedSource(lambda *_: [(2, 1, "x"), (1, 2, "x")])})
    first = feed.page(size=1)
    with pytest.raises(ValueError):
        feed.page(size=1, token=first.next)


def test_wrong_arguments():
    with pytest.raises(ValueError):
        MergedFeed({})
    feed = make_feed({"a": Rows()})
    for filters, size in ((None, 0), ({"at": object()}, 1), ({1: 2}, 1)):
        with pytest.raises(ValueError):
            feed.page(filters, size=size)


def test_the_baseline_agrees_while_nothing_is_written():
    sources = random_sources(random.Random(5))
    fetchers = {name: rows.fetch for name, rows in sources.items()}
    pages = [fetch_page(fetchers, {}, number=n, size=4) for n in range(12)]
    assert [row for page in pages for row in page] == full_sort(sources, True)


def test_the_benchmarks_variants_agree_and_places_read_less():
    offset, places = SUITE.variants
    data = offset.setup(10)
    try:
        first, second = offset.run(data), places.run(data)
    finally:
        offset.teardown(data)
    assert SUITE.equivalent(first, second) and second.rows_read < first.rows_read / 4
