import sqlite3
from contextlib import closing
from itertools import product

import pytest

from velopt.database.decide_before_read import baseline, first_disagreement, load_if_needed
from velopt.database.decide_before_read.benchmark import ROLES, shows_history

CHOICES = {"role": (*ROLES, None), "detail": (True, False)}


def late(role, detail):
    """The rule as it was, spread over several exits."""
    if role is None or role == "guest":
        return False
    if not detail:
        return False
    return role != "reader"


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE history (id INTEGER PRIMARY KEY, parent, event)")
        opened.executemany(
            "INSERT INTO history (parent, event) VALUES (?, ?)",
            ((n % 3 or None, f"event {n}") for n in range(30)),
        )
        yield opened


def test_the_early_test_equals_the_late_one_for_all_inputs():
    assert first_disagreement(shows_history, late, **CHOICES) is None


@pytest.mark.parametrize("where", ["1 = 1", "parent = :parent", "parent IS NULL", "1 = 0"])
def test_the_same_rows_for_every_combination(connection, where):
    for role, detail in product(*CHOICES.values()):
        options = {
            "needed": shows_history(role=role, detail=detail),
            "order_by": "id",
            "where": where,
            "parameters": {"parent": 2},
        }
        rows = load_if_needed(connection, "history", ("id", "event"), **options)
        assert rows == baseline.load_if_needed(connection, "history", ("id", "event"), **options)


def test_nothing_runs_when_nothing_is_needed(connection):
    statements = []
    connection.set_trace_callback(statements.append)
    assert load_if_needed(connection, "history", ["id"], needed=False, order_by="id") == []
    assert statements == []
    assert len(load_if_needed(connection, "history", ["id"], needed=True, order_by="id")) == 30
    assert len(statements) == 1


def test_a_wrong_early_test_is_found():
    def careless(role, detail):
        return detail and role != "guest"

    found = first_disagreement(careless, late, **CHOICES)
    assert found == {"role": "reader", "detail": True}
    assert careless(**found) != late(**found)


def test_every_combination_is_tried_and_generators_are_fine():
    seen = []

    def watch(a, b, c):
        seen.append((a, b, c))
        return a

    values = {"a": iter((True, False)), "b": range(3), "c": iter("xy")}
    assert first_disagreement(watch, lambda a, b, c: 1 if a else 0, **values) is None
    assert sorted(seen) == sorted(product((True, False), range(3), "xy"))


def test_inputs_without_values_are_refused():
    with pytest.raises(ValueError, match="no values to try for b"):
        first_disagreement(late, late, a=(1,), b=())


def test_wrong_arguments_are_found_even_if_nothing_is_needed(connection):
    for table, columns, order in (("h y", ["id"], "id"), ("history", ["i;"], "id")):
        with pytest.raises(ValueError, match="plain"):
            load_if_needed(connection, table, columns, needed=False, order_by=order)
    with pytest.raises(ValueError, match="column"):
        load_if_needed(connection, "history", [], needed=False, order_by="id")
    with pytest.raises(TypeError, match="needed"):
        load_if_needed(connection, "history", ["id"], order_by="id")
    with pytest.raises(sqlite3.OperationalError):
        load_if_needed(connection, "history", ["missing"], needed=True, order_by="id")
