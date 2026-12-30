import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.implied_condition import NotImplied, baseline, check_implied, with_implied
from velopt.database.implied_condition.benchmark import EXACT, IMPLIED, open_map

CONDITIONS = {"exact": EXACT, "implied": IMPLIED}


@pytest.fixture
def places():
    where = open_map(1500)
    with closing(where.connection) as connection:
        connection.execute("INSERT INTO places (name, lat, lon) VALUES ('nowhere', NULL, NULL)")
        connection.execute("INSERT INTO places (name, lat, lon) VALUES ('pole', 90, 0)")
        yield where


def random_questions(count):
    pick = random.Random(4)
    return [
        {
            "lat": pick.uniform(37, 43),
            "lon": pick.uniform(29, 37),
            "km": pick.choice([0, 1, 20, 90, 700, 9000]),
        }
        for _ in range(count)
    ]


def test_the_same_rows_for_many_questions(places):
    found = 0
    for question in random_questions(25):
        options = {**CONDITIONS, "order_by": "id", "parameters": question}
        rows = with_implied(places.connection, "places", ("id", "name"), **options)
        assert rows == baseline.with_implied(places.connection, "places", ("id", "name"), **options)
        found += len(rows)
    assert found > 100


@pytest.mark.parametrize("indexed", [True, False])
def test_the_function_runs_for_candidates_only(places, indexed):
    connection = places.connection
    if not indexed:
        connection.execute("DROP INDEX places_lat")
    question = {"lat": 40.0, "lon": 33.0, "km": 11.11}
    options = {**CONDITIONS, "order_by": "id", "parameters": question}
    candidates = connection.execute(
        "SELECT count(*) FROM places WHERE lat BETWEEN 39.9 AND 40.1"
    ).fetchone()[0]
    calls = []
    for select in (baseline.with_implied, with_implied):
        places.calls.clear()
        select(connection, "places", ["id"], **options)
        calls.append(len(places.calls))
    assert calls[0] == 1502 and 0 < calls[1] <= candidates + 1 < 200


def test_a_true_implication_passes(places):
    questions = random_questions(20)
    assert check_implied(places.connection, "places", **CONDITIONS, samples=iter(questions)) == 20
    assert check_implied(places.connection, "places", exact="id > 5", implied="id > 4") == 1


def test_a_counterexample_is_raised_with_its_row_and_parameters(places):
    questions = [{"lat": 40, "lon": 33, "km": km} for km in (0, 100, 300)]
    narrow = IMPLIED.replace("111.1", "200.0")
    with pytest.raises(NotImplied) as caught:
        check_implied(places.connection, "places", exact=EXACT, implied=narrow, samples=questions)
    error = caught.value
    assert error.parameters["km"] == 100 and abs(error.row["lat"] - 40) > 0.5
    sql = f"SELECT ({EXACT}), ({narrow}) FROM places WHERE id = :id"
    values = {**error.parameters, "id": error.row["id"]}
    assert places.connection.execute(sql, values).fetchone() == (1, 0)


@pytest.mark.parametrize(
    ("exact", "implied", "holds"),
    [
        ("id = 1", "id = 1", True),
        ("id = 1", "id = 2", False),
        ("lat IS NULL", "lat < 100", False),  # NULL is not true, so the row would be lost
        ("lat < 100", "lat IS NOT NULL", True),
        ("lat <= 90", "lat < 90", False),
        ("NULL", "1 = 0", True),
        ("1 = 0", "1 = 0", True),
        ("id = 1 OR id = 2", "id = 1 OR id = 3", False),
    ],
)
def test_borders_and_null(places, exact, implied, holds):
    if holds:
        assert check_implied(places.connection, "places", exact=exact, implied=implied) == 1
    else:
        with pytest.raises(NotImplied):
            check_implied(places.connection, "places", exact=exact, implied=implied)


def test_wrong_arguments(places):
    options = {**CONDITIONS, "order_by": "id"}
    with pytest.raises(ValueError, match="plain"):
        with_implied(places.connection, "places p", ["id"], **options)
    with pytest.raises(ValueError, match="column"):
        with_implied(places.connection, "places", [], **options)
    with pytest.raises(sqlite3.OperationalError):
        with_implied(places.connection, "places", ["id"], **{**options, "implied": "nope = 1"})
