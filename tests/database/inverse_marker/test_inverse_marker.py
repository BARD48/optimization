import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.inverse_marker import MinorityFlag
from velopt.database.inverse_marker.baseline import IndexedFlag

WRITES = {
    "insert": "INSERT OR IGNORE INTO {t} (id, name, active) VALUES (:key, 'n', :flag)",
    "replace": "INSERT OR REPLACE INTO {t} (id, name, active) VALUES (:key, 'r', :flag)",
    "upsert": "INSERT INTO {t} (id, active) VALUES (:key, :flag) "
    "ON CONFLICT (id) DO UPDATE SET active = excluded.active",
    "update": "UPDATE {t} SET active = :flag WHERE id = :key",
    "many": "UPDATE {t} SET active = :flag WHERE id % 5 = :key % 5",
    "other": "UPDATE {t} SET name = 'o' WHERE id = :key",
    "move": "UPDATE OR IGNORE {t} SET id = id + 3, active = :flag WHERE id = :key",
    "delete": "DELETE FROM {t} WHERE id = :key",
}


@pytest.fixture(params=["", None], ids=["implicit", "autocommit"])
def connection(request):
    with closing(sqlite3.connect(":memory:", isolation_level=request.param)) as opened:
        for table in ("mine", "theirs"):
            opened.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, name, active)")
        yield opened


@pytest.mark.parametrize("recursive", ["ON", "OFF"])
@pytest.mark.parametrize("usual", [0, 1])
@pytest.mark.parametrize("seed", [1, 2])
def test_every_write_path_keeps_both_selections_right(connection, seed, usual, recursive):
    pick = random.Random(seed)
    connection.execute(f"PRAGMA recursive_triggers = {recursive}")
    columns = ("id", "name", "active")
    mine = MinorityFlag(connection, "mine", "id", "active", usual=usual)
    theirs = IndexedFlag(connection, "theirs", "id", "active", usual=usual)

    def write(kind):
        values = {"key": pick.randrange(20), "flag": pick.choice([0, 1, 1, None])}
        for table in ("mine", "theirs"):
            connection.execute(WRITES[kind].format(t=table), values)

    for _ in range(15):
        write("insert")
    connection.commit()
    for flag in (mine, theirs):
        flag.install()
    for _ in range(120):
        write(pick.choice(list(WRITES)))
        assert mine.rare(columns) == theirs.rare(columns)
        assert mine.usual(columns) == theirs.usual(columns)
        assert mine.mismatches() == 0


def test_a_marker_written_by_hand_is_put_right(connection):
    flag = MinorityFlag(connection, "mine", "id", "active")
    flag.install()
    connection.execute("INSERT INTO mine (id, active, active_rare) VALUES (1, 1, 1), (2, 0, NULL)")
    assert flag.rare(["id"]) == [(2,)]
    connection.execute("UPDATE mine SET active_rare = 1 - coalesce(active_rare, 0)")
    assert flag.rare(["id"]) == [(2,)] and flag.mismatches() == 0


def test_a_usual_insert_does_not_write_twice(connection):
    MinorityFlag(connection, "mine", "id", "active").install()
    before = connection.total_changes
    connection.executemany("INSERT INTO mine (active) VALUES (?)", [(1,)] * 50)
    assert connection.total_changes - before == 50
    connection.execute("INSERT INTO mine (active) VALUES (0)")
    assert connection.total_changes - before == 52


def test_install_repairs_what_was_written_without_triggers(connection):
    flag = MinorityFlag(connection, "mine", "id", "active")
    flag.install()
    connection.execute("DROP TRIGGER mine_active_rare_new")
    connection.execute("INSERT INTO mine (id, active) VALUES (1, 0), (2, 1), (3, NULL)")
    assert flag.mismatches() == 2 and flag.rare(["id"]) == []
    connection.commit()
    flag.install()
    flag.install()
    assert flag.mismatches() == 0 and flag.rare(["id"]) == [(1,), (3,)]
    assert not connection.in_transaction


def test_the_rare_rows_come_from_the_partial_index(connection):
    flag = MinorityFlag(connection, "mine", "id", "active")
    flag.install()
    statements = []
    connection.set_trace_callback(statements.append)
    flag.rare(["id", "name"])
    connection.set_trace_callback(None)
    plan = [row[-1] for row in connection.execute(f"EXPLAIN QUERY PLAN {statements[0]}")]
    assert len(plan) == 1 and "mine_active_rare_rows" in plan[0]


def test_installing_can_be_rolled_back(connection):
    connection.execute("INSERT INTO mine (id, active) VALUES (1, 0)")
    connection.commit()
    connection.execute("BEGIN")
    MinorityFlag(connection, "mine", "id", "active").install()
    assert connection.in_transaction
    connection.rollback()
    names = connection.execute("SELECT name FROM pragma_table_info('mine')").fetchall()
    assert names == [("id",), ("name",), ("active",)]


def test_wrong_arguments(connection):
    with pytest.raises(ValueError, match="usual"):
        MinorityFlag(connection, "mine", "id", "active", usual=2)
    with pytest.raises(ValueError, match="plain"):
        MinorityFlag(connection, "mine", "id", "active IS 1 OR")
    with pytest.raises(sqlite3.OperationalError):
        MinorityFlag(connection, "mine", "id", "missing").install()
    assert not connection.in_transaction
    names = connection.execute("SELECT name FROM pragma_table_info('mine')").fetchall()
    assert ("missing_rare",) not in names
