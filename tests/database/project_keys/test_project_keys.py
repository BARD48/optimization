import json
import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.project_keys import NotSelected, Projection, baseline, select_json_keys

VALUES = [
    None,
    True,
    False,
    0,
    1,
    -2.5,
    1e300,
    2**80,
    "",
    "x'\"\\\n",
    "ş 😀",
    [],
    [None],
    {"a": {}},
]


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE documents (id INTEGER PRIMARY KEY, body TEXT)")
        yield opened


def store(connection, documents):
    connection.executemany("INSERT INTO documents (body) VALUES (?)", ((d,) for d in documents))


@pytest.mark.parametrize("ascii_only", [True, False])
@pytest.mark.parametrize("count", [0, 1, 80])
def test_the_same_values_as_in_the_parsed_document(connection, count, ascii_only):
    pick = random.Random(count)
    names = ["title", "state", "a b", "a.b", "0", "$", "it's", "[1]", "#-1"]
    store(
        connection,
        [
            json.dumps(
                {n: pick.choice(VALUES) for n in pick.sample(names, pick.randint(0, 9))},
                ensure_ascii=ascii_only,
            )
            for _ in range(count)
        ],
    )
    for wanted in (names, names[:2], names[2:3], ["never there"], ["title", "title"]):
        rows = select_json_keys(connection, "documents", "body", wanted)
        expected = baseline.select_json_keys(connection, "documents", "body", wanted)
        assert rows == expected
        assert [k for k, _ in rows] == list(range(1, count + 1))
        for (_, mine), (_, theirs) in zip(rows, expected, strict=True):
            for name in theirs:
                assert type(mine[name]) is type(theirs[name])


def test_missing_and_null_are_told_apart(connection):
    store(connection, ['{"state": null}', "{}", None, "[1]", '"state"', "null"])
    rows = [doc for _, doc in select_json_keys(connection, "documents", "body", ["state"])]
    assert "state" in rows[0] and rows[0]["state"] is None
    assert "state" not in rows[1] and rows[1].get("state", 5) == 5
    with pytest.raises(KeyError):
        rows[1]["state"]
    assert rows[2] is None
    assert [dict(row) for row in rows[3:5]] == [{}, {}]


def test_an_unlisted_key_is_an_error_everywhere(connection):
    store(connection, ['{"title": "t", "state": "open"}'])
    [(_, document)] = select_json_keys(connection, "documents", "body", ["title"])
    for read in (
        lambda: document["state"],
        lambda: document.get("state"),
        lambda: "state" in document,
    ):
        with pytest.raises(NotSelected, match="'state' was not fetched"):
            read()
    assert not issubclass(NotSelected, KeyError)
    assert dict(document) == {"title": "t"} and len(document) == 1
    assert isinstance(document, Projection) and "title" in repr(document)


def test_a_filter_with_a_parameter(connection):
    store(connection, [json.dumps({"n": n}) for n in range(10)])
    options = {"where": "id > :low", "parameters": {"low": 8}}
    rows = select_json_keys(connection, "documents", "body", ["n"], **options)
    assert rows == [(9, {"n": 8}), (10, {"n": 9})]
    assert rows == baseline.select_json_keys(connection, "documents", "body", ["n"], **options)


def test_sixty_keys_and_no_more(connection):
    names = [f"key{n}" for n in range(61)]
    store(connection, [json.dumps({name: n for n, name in enumerate(names) if n % 2})])
    [(_, document)] = select_json_keys(connection, "documents", "body", names[:60])
    assert dict(document) == {f"key{n}": n for n in range(1, 60, 2)}
    for wanted in (names, []):
        with pytest.raises(ValueError, match="between 1 and 60"):
            select_json_keys(connection, "documents", "body", wanted)


@pytest.mark.parametrize("name", ["", "ş", 'a"b', "a\\b", "a\nb"])
def test_keys_that_could_be_missed_are_refused(connection, name):
    with pytest.raises(ValueError, match="ASCII"):
        select_json_keys(connection, "documents", "body", [name])


def test_other_errors(connection):
    with pytest.raises(ValueError, match="plain"):
        select_json_keys(connection, "documents --", "body", ["a"])
    with pytest.raises(sqlite3.OperationalError):
        select_json_keys(connection, "documents", "missing", ["a"])
    store(connection, ["{broken"])
    with pytest.raises(sqlite3.OperationalError):
        select_json_keys(connection, "documents", "body", ["a"])
