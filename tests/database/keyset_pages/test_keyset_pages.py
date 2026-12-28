import base64
import json
import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.keyset_pages import CursorError, baseline, fetch_page, iter_keyset
from velopt.database.keyset_pages.benchmark import open_log

LISTING = {"order_by": "at", "key": "id"}


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE events (id PRIMARY KEY, at, note)")
        yield opened


def fill(connection, count, seed=1):
    pick = random.Random(seed)
    orders = [None, None, -1, 0, 1, 1.5, 2**53 + 1, 0.1 + 0.2, "", "a", "ş'"]
    connection.executemany(
        "INSERT INTO events VALUES (?, ?, ?)",
        ((n * 3, pick.choice(orders), f"note {n}") for n in pick.sample(range(count), count)),
    )


def in_order(connection, descending, where="1 = 1"):
    way = "DESC" if descending else "ASC"
    return connection.execute(
        f"SELECT id, at FROM events WHERE {where} ORDER BY at {way}, id {way}"
    ).fetchall()


@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("count", [0, 1, 7, 60])
def test_there_and_back_again(connection, count, descending, indexed):
    fill(connection, count, seed=count)
    if indexed:
        connection.execute("CREATE INDEX events_at ON events (at, id)")
    expected = in_order(connection, descending)
    for size in (1, 7, 59, 60, 61):
        options = {**LISTING, "size": size, "descending": descending}
        assert list(iter_keyset(connection, "events", ("id", "at"), **options)) == expected
        assert list(baseline.iter_keyset(connection, "events", ("id", "at"), **options)) == expected
        page = fetch_page(connection, "events", ("id", "at"), **options)
        assert page.previous is None
        pages = [page]
        while page.next:
            page = fetch_page(connection, "events", ("id", "at"), **options, cursor=page.next)
            assert page.rows and page.previous
            pages.append(page)
        assert [row for p in pages for row in p.rows] == expected
        for earlier in reversed(pages[:-1]):
            page = fetch_page(connection, "events", ("id", "at"), **options, cursor=page.previous)
            assert page.rows == earlier.rows and page.next == earlier.next
        assert page.previous is None


@pytest.mark.parametrize("descending", [False, True])
def test_rows_inserted_and_deleted_on_the_way(connection, descending):
    pick = random.Random(5)
    fill(connection, 80)
    before = in_order(connection, descending)
    seen, deleted, number = [], set(), 0
    for row in iter_keyset(
        connection, "events", ("id", "at"), **LISTING, size=4, descending=descending
    ):
        seen.append(row)
        for _ in range(2):
            number += 1
            order = pick.choice([None, 0, 1, "b"])
            if number < 100:
                connection.execute("INSERT INTO events VALUES (?, ?, '')", (number * 3 + 1, order))
        gone = pick.choice(before)[0]
        if len(deleted) < 20:
            deleted.add(gone)
            connection.execute("DELETE FROM events WHERE id = ?", (gone,))
    assert len(seen) == len(set(seen))
    old = [row for row in seen if row[0] % 3 == 0]
    assert [row for row in before if row[0] not in deleted] == [
        row for row in old if row[0] not in deleted
    ]
    assert seen == sorted(seen, key=in_full_order(connection, seen, descending))


def in_full_order(connection, rows, descending):
    with closing(sqlite3.connect(":memory:")) as other:
        other.execute("CREATE TABLE events (id, at)")
        other.executemany("INSERT INTO events VALUES (?, ?)", rows)
        places = {row: place for place, row in enumerate(in_order(other, descending))}
    return places.__getitem__


def test_a_place_survives_the_row_it_was_taken_from(connection):
    connection.executemany("INSERT INTO events VALUES (?, 1, '')", ((n,) for n in range(6)))
    page = fetch_page(connection, "events", ["id"], **LISTING, size=2)
    connection.execute("DELETE FROM events WHERE id IN (1, 2)")
    page = fetch_page(connection, "events", ["id"], **LISTING, size=2, cursor=page.next)
    assert page.rows == [(3,), (4,)]
    connection.execute("DELETE FROM events")
    empty = fetch_page(connection, "events", ["id"], **LISTING, size=2, cursor=page.next)
    assert empty.rows == [] and empty.next is None and empty.previous is None


def test_a_filter_with_parameters(connection):
    fill(connection, 50)
    options = {**LISTING, "size": 4, "where": "id > :low OR at IS NULL", "parameters": {"low": 90}}
    rows = list(iter_keyset(connection, "events", ("id", "at"), **options))
    assert rows == in_order(connection, False, "id > 90 OR at IS NULL")


def cursor_with(*parts):
    return base64.urlsafe_b64encode(json.dumps(parts).encode()).decode()


def test_cursors_that_are_not_ours_are_refused(connection):
    fill(connection, 20)
    good = fetch_page(connection, "events", ["id"], **LISTING, size=2).next
    listing = json.loads(base64.urlsafe_b64decode(good))[0]
    bad = ["", "%%%", "ş", good[:-5], good[1:], "AAAA", cursor_with(), cursor_with(listing)]
    bad += [cursor_with(listing, *rest) for rest in ((0, 1, 1), (False, [1], 1), (False, 1, None))]
    bad += [cursor_with(listing + 1, False, 1, 1), cursor_with(listing, False, 1, 1, 1)]
    for cursor in bad:
        with pytest.raises(CursorError):
            fetch_page(connection, "events", ["id"], **LISTING, size=2, cursor=cursor)
    for other in ({"descending": True}, {"order_by": "note"}, {"order_by": "id"}):
        with pytest.raises(CursorError, match="another list"):
            fetch_page(connection, "events", ["id"], **{**LISTING, **other}, size=2, cursor=good)


def test_wrong_arguments(connection):
    with pytest.raises(ValueError, match="size"):
        fetch_page(connection, "events", ["id"], **LISTING, size=0)
    with pytest.raises(ValueError, match="plain"):
        fetch_page(connection, "events", ["id"], order_by="at DESC", key="id", size=1)
    connection.execute("INSERT INTO events VALUES (x'00', x'00', '')")
    connection.execute("INSERT INTO events VALUES (x'01', x'00', '')")
    with pytest.raises(ValueError, match="NULL only"):
        fetch_page(connection, "events", ["id"], **LISTING, size=1)


@pytest.mark.parametrize("descending", [False, True])
def test_a_deep_page_searches_the_index_and_sorts_nothing(connection, descending):
    fill(connection, 60)
    connection.execute("CREATE INDEX events_at ON events (at, id)")
    page = fetch_page(connection, "events", ["id"], **LISTING, size=30, descending=descending)
    statements = []
    connection.set_trace_callback(statements.append)
    fetch_page(
        connection,
        "events",
        ["id"],
        **LISTING,
        size=5,
        descending=descending,
        cursor=page.next,
    )
    connection.set_trace_callback(None)
    plan = [row[-1] for row in connection.execute(f"EXPLAIN QUERY PLAN {statements[0]}")]
    assert not any("TEMP B-TREE" in line or "SCAN events" in line for line in plan)
    assert any("SEARCH events" in line for line in plan)


def test_the_work_of_a_page_does_not_depend_on_its_depth():
    def steps(read):
        count = []
        connection.set_progress_handler(lambda: count.append(1), 1)
        rows = read()
        connection.set_progress_handler(None, 0)
        return rows, len(count)

    options = {**LISTING, "size": 10}
    with closing(open_log(3000)) as connection:
        place = fetch_page(connection, "events", [], **{**LISTING, "size": 2500}).next
        _, first = steps(lambda: fetch_page(connection, "events", ["id"], **options))
        deep, by_place = steps(
            lambda: fetch_page(connection, "events", ["id"], **options, cursor=place)
        )
        rows, by_number = steps(
            lambda: baseline.fetch_page(connection, "events", ["id"], **options, number=250)
        )
    assert deep.rows == rows
    assert by_place < first * 4
    assert by_number > first * 20
