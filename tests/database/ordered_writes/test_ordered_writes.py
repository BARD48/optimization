"""Everything that needs no server: merging, ordering, the statements and the calls."""

import random
from contextlib import nullcontext
from datetime import UTC, date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database.ordered_writes import (  # noqa: E402
    baseline,
    in_lock_order,
    keep_last,
    lock_in_order,
    optimized,
    upsert_in_order,
)

TEXTS = ["a", "B", "b", "_", "10", "9", "é", "e\u0301", "z", "Z", "ß", "\U0001f600", "\uffff"]


def add(earlier, later):
    return (*earlier[:-1], earlier[-1] + later[-1])


def test_merge_and_order_equal_a_plain_model():
    draw = random.Random(8)
    for _ in range(300):
        rows = [
            (draw.choice(TEXTS), draw.randrange(3), draw.randrange(10))
            for _ in range(draw.randrange(20))
        ]
        model = {}
        for name, number, amount in rows:
            model[name, number] = model.get((name, number), 0) + amount
        got = in_lock_order(iter(rows), key_width=2, merge=add)
        assert got == [(*key, model[key]) for key in sorted(model)]
        shuffled = draw.sample(rows, len(rows))
        assert in_lock_order(shuffled, key_width=2, merge=add) == got
        plain = baseline.as_given(rows, key_width=2, merge=add)
        assert sorted(plain) == got
        assert [row[:2] for row in plain] == list(dict.fromkeys(row[:2] for row in rows))


def test_text_is_ordered_by_its_bytes():
    got = [row[0] for row in in_lock_order([(text,) for text in TEXTS])]
    assert got == sorted(TEXTS, key=str.encode)
    assert got.index("B") < got.index("a")  # no language's rules


@pytest.mark.parametrize(
    "keys",
    [
        [5, -1, 2**70, 0],
        [b"b", b"\x00", b""],
        [True, False],
        [UUID(int=9), UUID(int=2**127)],
        [date(2024, 3, 1), date(1999, 1, 1)],
        [datetime(2024, 1, 1, tzinfo=UTC), datetime(2020, 1, 1, tzinfo=UTC)],
    ],
)
def test_every_accepted_type_is_sorted(keys):
    assert [row[0] for row in in_lock_order([(key,) for key in keys])] == sorted(keys)


def test_one_instant_in_two_zones_is_one_key():
    noon = datetime(2024, 1, 1, 12, tzinfo=UTC)
    same = noon.astimezone(timezone(timedelta(hours=3)))
    assert in_lock_order([(noon, 1), (same, 2)], merge=keep_last) == [(same, 2)]


@pytest.mark.parametrize(
    ("rows", "error", "word"),
    [
        ([(None,)], TypeError, "no dependable order"),
        ([(1.5,)], TypeError, "no dependable order"),
        ([(1,), ("1",)], TypeError, "other types"),
        ([(1,), (True,)], TypeError, "other types"),
        ([(date(2024, 1, 1),), (datetime(2024, 1, 1),)], TypeError, "other types"),
        ([(datetime(2024, 1, 1),), (datetime(2024, 1, 1, tzinfo=UTC),)], TypeError, "offset"),
        ([(1, "x"), (1, "y")], ValueError, "twice"),
        ([()], ValueError, "no key"),
    ],
)
def test_keys_without_a_common_order_are_refused(rows, error, word):
    with pytest.raises(error, match=word):
        in_lock_order(rows)


def test_a_rule_must_keep_the_key():
    with pytest.raises(ValueError, match="changed the key"):
        in_lock_order([(1, 2), (1, 3)], merge=lambda a, b: (2, 3))
    with pytest.raises(ValueError, match="at least 1"):
        in_lock_order([], key_width=0)


class Recording:
    """Stands for a connection and keeps what would be sent."""

    def __init__(self, *, autocommit=True):
        self.autocommit = autocommit
        self.info = SimpleNamespace(transaction_status=psycopg.pq.TransactionStatus.IDLE)
        self.sent = []
        self.rowcount = 0

    def transaction(self):
        return nullcontext()

    def cursor(self):
        return nullcontext(self)

    def executemany(self, statement, rows):
        self.sent.append((statement.as_string(None), list(rows)))
        self.rowcount = len(rows)

    def execute(self, statement, parameters):
        self.sent.append((statement.as_string(None), parameters))
        return SimpleNamespace(fetchall=list)


def test_the_upsert_sends_one_statement_with_sorted_rows():
    connection = Recording()
    rows = [("b", 2, 1), ("a", 9, 1), ("b", 1, 1), ("b", 2, 5)]
    done = upsert_in_order(connection, "t", ["k", "n"], ["v"], rows, merge=keep_last)
    assert done == 3
    assert connection.sent == [
        (
            'INSERT INTO "t" ("k", "n", "v") VALUES (%s, %s, %s) ON CONFLICT ("k", "n")'
            ' DO UPDATE SET "v" = EXCLUDED."v"',
            [("a", 9, 1), ("b", 1, 1), ("b", 2, 5)],
        )
    ]


def test_without_further_columns_existing_rows_are_left_alone():
    connection = Recording()
    upsert_in_order(connection, 'odd"name', ["k"], [], [(2,), (1,)])
    assert connection.sent == [
        ('INSERT INTO "odd""name" ("k") VALUES (%s) ON CONFLICT ("k") DO NOTHING', [(1,), (2,)])
    ]


def test_nothing_and_refused_arguments_send_nothing():
    connection = Recording()
    assert upsert_in_order(connection, "t", ["k"], ["v"], []) == 0
    for key, columns in (([], ["v"]), (["k"], ["k"])):
        with pytest.raises(ValueError, match="no column twice"):
            upsert_in_order(connection, "t", key, columns, [(1, 2)])
    with pytest.raises(ValueError, match="holds 2 values"):
        upsert_in_order(connection, "t", ["k"], ["v"], [(1, 2), (2,)])
    with pytest.raises(ValueError, match="twice"):
        upsert_in_order(connection, "t", ["k"], ["v"], [(1, 2), (1, 3)])
    assert connection.sent == []


def test_text_keys_are_locked_by_their_bytes_and_numbers_as_they_are():
    connection = Recording(autocommit=False)
    lock_in_order(connection, "t", ["name", "n"], [("b", 1), ("a", 2), ("b", 1)])
    lock_in_order(connection, "t", ["id"], [(3,), (1,)], for_delete=True)
    assert connection.sent == [
        (
            'SELECT "name", "n" FROM "t" WHERE ("name", "n") IN ((%s, %s), (%s, %s))'
            ' ORDER BY "name" COLLATE "C", "n" FOR NO KEY UPDATE',
            ["a", 2, "b", 1],
        ),
        ('SELECT "id" FROM "t" WHERE ("id") IN ((%s), (%s)) ORDER BY "id" FOR UPDATE', [1, 3]),
    ]


def test_many_keys_are_locked_in_parts_that_keep_the_order(monkeypatch):
    monkeypatch.setattr(optimized, "_PARAMETERS", 4)
    connection = Recording(autocommit=False)
    lock_in_order(connection, "t", ["id"], [(n,) for n in (7, 2, 9, 4, 1, 8, 3, 6, 5)])
    assert [parameters for _, parameters in connection.sent] == [[1, 2, 3, 4], [5, 6, 7, 8], [9]]


def test_locking_needs_a_transaction_and_fitting_keys():
    with pytest.raises(RuntimeError, match="open transaction"):
        lock_in_order(Recording(), "t", ["id"], [(1,)])
    with pytest.raises(ValueError, match="holds 1"):
        lock_in_order(Recording(autocommit=False), "t", ["id"], [(1, 2)])
    with pytest.raises(ValueError, match="key column"):
        lock_in_order(Recording(autocommit=False), "t", [], [])
    assert lock_in_order(Recording(autocommit=False), "t", ["id"], []) == []


def test_the_baseline_keeps_the_order_of_the_input():
    connection = Recording()
    baseline.upsert_as_given(connection, "t", ["k"], ["v"], [(2, 1), (1, 1)], merge=keep_last)
    assert connection.sent[0][1] == [(2, 1), (1, 1)]
