import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.once_per_group import baseline, per_group_function

OPTIONS = {"key": "id", "group": "folder", "function": "seal"}


@pytest.fixture
def library():
    calls = []

    def seal(folder):
        calls.append(folder)
        return None if folder == 3 else f"<{folder}>"

    with closing(sqlite3.connect(":memory:")) as connection:
        connection.create_function("seal", 1, seal)
        connection.execute("CREATE TABLE documents (id INTEGER PRIMARY KEY, folder, state)")
        yield connection, calls


@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize("where", ["1 = 1", "state = :state", "folder IS NULL", "1 = 0"])
@pytest.mark.parametrize("count", [0, 1, 300])
def test_the_same_answers_with_one_call_per_parent(library, count, where, indexed):
    connection, calls = library
    pick = random.Random(count)
    folders = [None, None, 1, 2, 3, "1", "a", 2.5, b"x"]
    connection.executemany(
        "INSERT INTO documents (folder, state) VALUES (?, ?)",
        ((pick.choice(folders), pick.choice(["open", "done"])) for _ in range(count)),
    )
    if indexed:
        connection.execute("CREATE INDEX documents_folder ON documents (folder)")
    options = {**OPTIONS, "where": where, "parameters": {"state": "open"} if ":" in where else None}
    expected = baseline.per_group_function(connection, "documents", **options)
    assert len(calls) == len(expected)
    parents = {(type(folder), folder) for folder in calls}
    calls.clear()
    assert per_group_function(connection, "documents", **options) == expected
    assert len(calls) == len(parents)
    assert {(type(folder), folder) for folder in calls} == parents


def test_built_in_functions_work_as_well(library):
    connection, _ = library
    connection.execute("INSERT INTO documents (folder) VALUES ('ab'), (NULL), ('ab')")
    rows = per_group_function(connection, "documents", **{**OPTIONS, "function": "upper"})
    assert rows == [(1, "AB"), (2, None), (3, "AB")]


def test_an_error_in_the_function(library):
    connection, _ = library
    connection.create_function("fails", 1, lambda folder: 1 / 0)
    connection.execute("INSERT INTO documents (folder) VALUES (1)")
    with pytest.raises(sqlite3.OperationalError):
        per_group_function(connection, "documents", **{**OPTIONS, "function": "fails"})


def test_wrong_names(library):
    connection, _ = library
    for change in ({"key": "id,"}, {"group": "a b"}, {"function": "seal(1) --"}):
        with pytest.raises(ValueError, match="plain"):
            per_group_function(connection, "documents", **{**OPTIONS, **change})
    for change in ({"key": "missing"}, {"group": "missing"}, {"function": "missing"}):
        with pytest.raises(sqlite3.OperationalError):
            per_group_function(connection, "documents", **{**OPTIONS, **change})
