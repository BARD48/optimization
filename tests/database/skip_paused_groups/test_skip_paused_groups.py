import random
import sqlite3
import threading
from contextlib import closing

import pytest

from velopt.database.skip_paused_groups import (
    GroupItem,
    baseline,
    claim_next_active,
    create_group_queue,
)


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("PRAGMA foreign_keys = 1")
        create_group_queue(opened)
        yield opened


def add(connection, groups="", items=(), paused=""):
    with connection:
        connection.executemany(
            "INSERT INTO work_group VALUES (?, ?)", ((name, name in paused) for name in groups)
        )
        connection.executemany(
            "INSERT INTO work_item (group_name, payload) VALUES (?, ?)",
            ((name, f"for {name}") for name in items),
        )


def pause(connection, name, paused=True):
    with connection:
        connection.execute("UPDATE work_group SET paused = ? WHERE name = ?", (paused, name))


def test_no_group_no_item_and_all_paused(connection):
    assert claim_next_active(connection) is None
    add(connection, "ab", paused="b")
    assert claim_next_active(connection) is None
    add(connection, items="b")
    assert claim_next_active(connection) is None
    assert not connection.in_transaction
    assert connection.execute("SELECT state FROM work_item").fetchall() == [("waiting",)]


def test_age_decides_among_open_groups_and_a_backlog_comes_next(connection):
    add(connection, "abc", "aabcbca", paused="a")
    claimed = [claim_next_active(connection) for _ in range(2)]
    assert claimed == [GroupItem(3, "b", "for b"), GroupItem(4, "c", "for c")]
    pause(connection, "a", False)
    rest = [claim_next_active(connection) for _ in range(6)]
    assert [item and item.id for item in rest] == [1, 2, 5, 6, 7, None]


@pytest.mark.parametrize("seed", range(4))
def test_it_claims_the_same_items_as_the_walk_by_age(seed):
    pick = random.Random(seed)
    with (
        closing(sqlite3.connect(":memory:")) as one,
        closing(sqlite3.connect(":memory:")) as two,
    ):
        for connection in (one, two):
            create_group_queue(connection)
            add(connection, "abcdef", paused="ab")
        for _ in range(300):
            action, group = pick.random(), pick.choice("abcdef")
            paused, many = pick.random() < 0.5, pick.choices("abcdef", k=3)
            if action < 0.3:
                for connection in (one, two):
                    add(connection, items=many)
            elif action < 0.4:
                for connection in (one, two):
                    pause(connection, group, paused)
            else:
                assert claim_next_active(one) == baseline.claim_by_age(two)


def test_the_work_does_not_grow_with_the_paused_items(connection):
    add(connection, "abc", "bcbcbcbc", paused="a")

    def steps(claim):
        ticks = []
        connection.set_progress_handler(lambda: ticks.append(1), 1)
        assert claim(connection) is not None
        connection.set_progress_handler(None, 0)
        return len(ticks)

    before = steps(claim_next_active)
    with connection:
        connection.execute(
            "WITH RECURSIVE n (i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n LIMIT 5000)"
            " INSERT INTO work_item (id, group_name, payload) SELECT -i, 'a', 'old' FROM n"
        )
    assert steps(claim_next_active) < before + 20
    assert steps(baseline.claim_by_age) > 5000


def test_threads_never_get_the_same_item(tmp_path):
    path = tmp_path / "queue.db"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        create_group_queue(connection)
        add(connection, "abc", "abc" * 40, paused="b")
    claimed, errors, start = [], [], threading.Barrier(4)

    def work():
        try:
            with closing(sqlite3.connect(path, timeout=20)) as mine:
                start.wait(10)
                while item := claim_next_active(mine):
                    claimed.append(item.id)
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not errors
    assert sorted(claimed) == [n for n in range(1, 121) if n % 3 != 2]


def test_inside_a_transaction_the_caller_decides(connection):
    add(connection, "a", "a")
    connection.execute("BEGIN")
    assert claim_next_active(connection) == GroupItem(1, "a", "for a")
    assert connection.in_transaction
    connection.rollback()
    assert claim_next_active(connection) == GroupItem(1, "a", "for a")


def test_a_busy_database_is_an_error_and_claims_nothing(tmp_path):
    path = tmp_path / "queue.db"
    with (
        closing(sqlite3.connect(path, timeout=0)) as one,
        closing(sqlite3.connect(path, timeout=0)) as two,
    ):
        create_group_queue(one)
        add(one, "a", "a")
        one.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            claim_next_active(two)
        assert not two.in_transaction
        one.rollback()
        assert claim_next_active(two) == GroupItem(1, "a", "for a")


def test_creating_is_all_or_nothing(connection):
    with pytest.raises(sqlite3.OperationalError, match="exists"):
        create_group_queue(connection)
    assert not connection.in_transaction
    with closing(sqlite3.connect(":memory:")) as other:
        other.execute("CREATE TABLE work_item (x)")
        with pytest.raises(sqlite3.OperationalError, match="exists"):
            create_group_queue(other)
        assert [name for (name,) in other.execute("SELECT name FROM sqlite_master")] == [
            "work_item"
        ]
