import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.rank_in_database import baseline, top_per_group

OPTIONS = {"group": "player", "order_by": "points", "key": "id", "columns": ("id", "note")}


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, player, points, note)")
        yield opened


def fill(connection, count, seed):
    pick = random.Random(seed)
    connection.executemany(
        "INSERT INTO games VALUES (?, ?, ?, ?)",
        (
            (n, pick.choice(["ada", "bo", 7, None]), pick.choice([None, 0, 1, 1.5, -2]), f"n{n}")
            for n in pick.sample(range(count * 2), count)
        ),
    )


@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize("groups", [None, ("bo", "nobody", "ada"), (7,), ()])
@pytest.mark.parametrize("count", [0, 1, 80])
def test_the_same_winners_in_the_same_order(connection, count, groups, indexed):
    fill(connection, count, seed=count)
    if indexed:
        connection.execute("CREATE INDEX games_rank ON games (player, points DESC, id)")
    for limit in (1, 2, 20, 1000):
        options = {**OPTIONS, "limit": limit, "groups": groups}
        best = top_per_group(connection, "games", **options)
        expected = baseline.top_per_group(connection, "games", **options)
        assert best == expected and list(best) == list(expected)
        assert all(len(rows) <= limit for rows in best.values())


def test_ties_are_cut_by_the_key(connection):
    connection.executemany("INSERT INTO games VALUES (?, 'ada', 5, '')", [(9,), (3,), (7,), (1,)])
    best = top_per_group(connection, "games", **{**OPTIONS, "columns": ("id",)}, limit=2)
    assert best == {"ada": [(1,), (3,)]}


def test_a_group_without_rows_is_there_when_it_was_asked_for(connection):
    connection.execute("INSERT INTO games VALUES (1, 'ada', NULL, NULL)")
    best = top_per_group(connection, "games", **OPTIONS, limit=1, groups=["cy", "ada", "cy"])
    assert best == {"cy": [], "ada": [(1, None)]} and list(best) == ["cy", "ada"]


def test_wide_values_are_opened_for_the_winners_only(connection):
    fill(connection, 200, seed=1)
    opened = []
    connection.create_function("seen", 1, lambda note: opened.append(note) or note)
    connection.execute(
        "CREATE VIEW watched AS SELECT id, player, points, seen(note) AS note FROM games"
    )
    best = top_per_group(connection, "watched", **OPTIONS, limit=3)
    assert len(opened) == sum(map(len, best.values())) == 12


def test_a_row_factory_does_not_disturb(connection):
    fill(connection, 10, seed=2)
    expected = top_per_group(connection, "games", **OPTIONS, limit=2)
    connection.row_factory = lambda cursor, row: {"n": len(row)}
    assert top_per_group(connection, "games", **OPTIONS, limit=2) == expected


def test_wrong_arguments(connection):
    with pytest.raises(ValueError, match="limit"):
        top_per_group(connection, "games", **OPTIONS, limit=0)
    with pytest.raises(ValueError, match="NULL"):
        top_per_group(connection, "games", **OPTIONS, limit=1, groups=["ada", None])
    with pytest.raises(ValueError, match="column"):
        top_per_group(connection, "games", **{**OPTIONS, "columns": ()}, limit=1)
    with pytest.raises(ValueError, match="plain"):
        top_per_group(connection, "games", **{**OPTIONS, "order_by": "points DESC"}, limit=1)
    for change in ({"group": "missing"}, {"order_by": "missing"}, {"columns": ("missing",)}):
        with pytest.raises(sqlite3.OperationalError):
            top_per_group(connection, "games", **{**OPTIONS, **change}, limit=1)
