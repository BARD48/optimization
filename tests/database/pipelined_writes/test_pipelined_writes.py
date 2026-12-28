import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import Step, WriteFailed, reserve_ids, write_family  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.pipelined_writes import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

PARENT = "INSERT INTO parent (id, name) VALUES (%s, %s)"
CHILD = "INSERT INTO child (parent_id, amount) VALUES (%s, %s)"


@pytest.fixture
def connection():
    with scratch() as place:
        with place.connect() as opened:
            opened.execute(
                "CREATE TABLE parent (id serial PRIMARY KEY, name text UNIQUE);"
                "CREATE TABLE child (place serial, parent_id integer REFERENCES parent,"
                " amount integer CHECK (amount >= 0))"
            )
            yield opened
        assert place.none_left()


def family(parents, children):
    return [
        Step("parents", PARENT, [(n, f"p{n}") for n in range(1, parents + 1)]),
        Step(
            "children",
            CHILD,
            [(n, c) for n in range(1, parents + 1) for c in range(children)],
        ),
    ]


def stored(connection):
    return (
        connection.execute("SELECT * FROM parent ORDER BY id").fetchall(),
        connection.execute("SELECT * FROM child ORDER BY place").fetchall(),
    )


@pytest.mark.parametrize("batch", [1, 7, 500])
def test_the_rows_and_their_order_are_those_of_row_by_row(connection, batch):
    steps = family(5, 6)
    written = baseline.write_rows(connection, steps)
    usual = stored(connection)
    connection.execute("TRUNCATE parent, child RESTART IDENTITY")
    assert write_family(connection, steps, batch=batch) == written == {"parents": 5, "children": 30}
    assert stored(connection) == usual


@pytest.mark.parametrize("batch", [1, 4, 500])
def test_the_row_that_failed_is_named_wherever_it_is(connection, batch):
    for bad in (0, 1, 3, 4, 9):
        steps = family(1, 10)
        rows = list(steps[1].rows)
        rows[bad] = (1, -1)
        with pytest.raises(WriteFailed) as caught:
            write_family(connection, [steps[0], Step("children", CHILD, rows)], batch=batch)
        assert (caught.value.step, caught.value.index) == ("children", bad)
        assert isinstance(caught.value.__cause__, psycopg.errors.CheckViolation)
        assert stored(connection) == ([], [])
    assert write_family(connection, family(1, 1)) == {"parents": 1, "children": 1}


def test_the_first_of_two_bad_rows_is_named(connection):
    steps = [Step("parents", PARENT, [(1, "a"), (2, "a"), (1, "b")])]
    with pytest.raises(WriteFailed) as caught:
        write_family(connection, steps)
    assert caught.value.index == 1


def test_a_value_the_driver_cannot_send_is_named_too(connection):
    steps = [Step("parents", PARENT, [(1, "a"), (2, object()), (3, "c")])]
    with pytest.raises(WriteFailed) as caught:
        write_family(connection, steps)
    assert caught.value.index == 1
    assert isinstance(caught.value.__cause__, psycopg.ProgrammingError)
    assert stored(connection) == ([], [])


def test_children_before_their_parents_are_refused(connection):
    parents, children = family(2, 2)
    with pytest.raises(WriteFailed, match="row 0 of 'children'") as caught:
        write_family(connection, [children, parents])
    assert isinstance(caught.value.__cause__, psycopg.errors.ForeignKeyViolation)


def test_an_error_while_the_rows_are_made_rolls_back(connection):
    def rows():
        yield 1, "a"
        raise OSError("the source ended")

    with pytest.raises(OSError, match="ended"):
        write_family(connection, [Step("parents", PARENT, rows())], batch=1)
    assert stored(connection) == ([], [])


def test_an_outer_transaction_can_go_on_after_an_error(connection):
    with connection.transaction():
        connection.execute(PARENT, (1, "outer"))
        with pytest.raises(WriteFailed):
            write_family(connection, [Step("parents", PARENT, [(2, "x"), (1, "again")])])
        write_family(connection, [Step("parents", PARENT, [(3, "later")])])
    assert stored(connection)[0] == [(1, "outer"), (3, "later")]


def test_rows_that_were_there_already_are_not_counted(connection):
    query = "INSERT INTO parent (id, name) VALUES (%s, %s) ON CONFLICT DO NOTHING"
    write_family(connection, [Step("parents", query, [(1, "a")])])
    assert write_family(connection, [Step("parents", query, [(1, "a"), (2, "b")])]) == {
        "parents": 1
    }


def test_statements_share_round_trips(connection, monkeypatch):
    opened = []
    pipeline = type(connection).pipeline

    def counting(self):
        opened.append(1)
        return pipeline(self)

    monkeypatch.setattr(type(connection), "pipeline", counting)
    write_family(connection, family(5, 9), batch=20)  # 50 statements
    assert len(opened) == 3


def test_nothing_to_write_is_fine(connection):
    assert write_family(connection, []) == {}
    assert write_family(connection, [Step("parents", PARENT, [])]) == {"parents": 0}


def test_wrong_settings_are_refused(connection):
    with pytest.raises(ValueError, match="batch"):
        write_family(connection, [], batch=0)
    with pytest.raises(ValueError, match="two steps"):
        write_family(connection, [Step("a", PARENT, []), Step("a", PARENT, [])])


def test_reserved_ids_are_new_and_never_given_again(connection):
    connection.execute(PARENT, [*reserve_ids(connection, "parent", "id", 1), "a"])
    ids = reserve_ids(connection, "parent", "id", 5)
    assert ids == [2, 3, 4, 5, 6]
    later = connection.execute("INSERT INTO parent (name) VALUES ('z') RETURNING id").fetchone()
    assert later == (7,)
    assert reserve_ids(connection, "parent", "id", 0) == []
    with pytest.raises(ValueError, match="no sequence"):
        reserve_ids(connection, "parent", "name", 1)
    with pytest.raises(ValueError, match="negative"):
        reserve_ids(connection, "parent", "id", -1)
