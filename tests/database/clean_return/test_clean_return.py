import sqlite3
import threading
from contextlib import closing

import pytest

from velopt.database.clean_return import CleanPool, PoolBusy, baseline


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "pool.db"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("CREATE TABLE item (id INTEGER PRIMARY KEY, name TEXT)")
        connection.execute("INSERT INTO item (name) VALUES ('a'), ('b'), ('c')")
        connection.commit()
    return path


@pytest.fixture
def opened():
    connections = []
    yield connections
    for connection in connections:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")


@pytest.fixture
def pool(path, opened):
    def connect():
        connection = sqlite3.connect(path, check_same_thread=False, timeout=1)
        connection.execute("PRAGMA foreign_keys = 1")
        connection.execute("CREATE TEMP TABLE ours (x)")
        connection.row_factory = lambda cursor, row: list(row)
        opened.append(connection)
        return connection

    with CleanPool(connect, 1) as made:
        yield made


def view(connection):
    """What a user can notice."""
    settings = ["foreign_keys", "query_only", "synchronous", "busy_timeout", "temp_store"]
    return {
        "rows": connection.execute("SELECT * FROM item ORDER BY id").fetchall(),
        "transaction": connection.in_transaction,
        "isolation": connection.isolation_level,
        "settings": [connection.execute(f"PRAGMA {name}").fetchall() for name in settings],
        "temporary": connection.execute("SELECT name FROM sqlite_temp_master").fetchall(),
        "files": [row[1] for row in connection.execute("PRAGMA database_list")],
        "like": connection.execute("SELECT 'a' LIKE 'A'").fetchall(),
    }


def run(*statements):
    def leave(connection):
        for statement in statements:
            connection.execute(statement)

    return leave


def set_attributes(connection):
    connection.row_factory = sqlite3.Row
    connection.text_factory = bytes
    connection.isolation_level = None


def set_callbacks(connection):
    connection.set_progress_handler(lambda: 1, 1)
    connection.set_authorizer(lambda *_: sqlite3.SQLITE_DENY)
    connection.set_trace_callback(lambda _: 1 / 0)


@pytest.mark.parametrize(
    "leave",
    [
        run("INSERT INTO item (name) VALUES ('uncommitted')"),
        run("BEGIN IMMEDIATE"),
        run("SAVEPOINT mine", "DELETE FROM item"),
        run("PRAGMA foreign_keys = 0", "PRAGMA synchronous = OFF", "PRAGMA busy_timeout = 7"),
        run("PRAGMA query_only = 1"),
        run("CREATE TEMP TABLE item AS SELECT 1 AS id, 'hides the real one' AS name"),
        run('CREATE TEMP TABLE "odd ""name" (x UNIQUE)', "CREATE TEMP VIEW v AS SELECT 1"),
        run("CREATE TEMP TRIGGER t AFTER INSERT ON item BEGIN DELETE FROM item; END"),
        run("ATTACH ':memory:' AS \"an other\"", 'CREATE TABLE "an other".item (x)'),
        set_attributes,
        set_callbacks,
    ],
)
def test_the_next_user_sees_a_connection_as_new(pool, leave, opened):
    with pool.connection() as connection:
        fresh = view(connection)
        assert fresh["rows"] == [[1, "a"], [2, "b"], [3, "c"]]
    with pool.connection() as connection:
        leave(connection)
    with pool.connection() as connection:
        assert view(connection) == fresh
    assert pool.discarded == 0 and len(opened) == 1  # it was set back, not replaced


@pytest.mark.parametrize(
    "leave",
    [
        run("PRAGMA case_sensitive_like = 1"),
        run("DROP TABLE ours"),
        lambda connection: connection.close(),
    ],
)
def test_what_cannot_be_undone_costs_the_connection(pool, leave, opened):
    with pool.connection() as connection:
        fresh = view(connection)
    with pool.connection() as connection:
        leave(connection)
    assert pool.discarded == 1
    with pool.connection() as connection:
        assert view(connection) == fresh and connection is opened[1]


def test_a_half_read_cursor_would_show_the_past(pool, path, opened):
    many = "WITH RECURSIVE n (i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n LIMIT 99) SELECT i"
    with pool.connection() as connection:
        unfinished = connection.execute(f"{many} FROM n, item")
        unfinished.fetchone()
    assert pool.discarded == 1
    with closing(sqlite3.connect(path)) as other:
        other.execute("DELETE FROM item")
        other.commit()
    with pool.connection() as connection:
        assert connection.execute("SELECT count(*) FROM item").fetchone() == [0]
    del unfinished


@pytest.mark.skipif(not hasattr(sqlite3.Connection, "autocommit"), reason="Python 3.12 or newer")
def test_the_newer_transaction_mode_is_set_back_without_a_commit(pool, opened):
    with pool.connection() as connection:
        connection.autocommit = False
        connection.execute("DELETE FROM item")
    with pool.connection() as connection:
        assert not connection.in_transaction and len(view(connection)["rows"]) == 3
    assert (pool.discarded, len(opened)) == (0, 1)


def test_a_trusting_pool_passes_everything_on(path):
    pool = baseline.TrustingPool(lambda: sqlite3.connect(path, check_same_thread=False), 1)
    with pool.connection() as connection:
        run("CREATE TEMP TABLE x (y)", "DELETE FROM item")(connection)
    with pool.connection() as connection:
        assert connection.in_transaction and view(connection)["temporary"] == [("x",)]
        assert view(connection)["rows"] == []
    pool.close()


def test_an_error_in_the_block_is_passed_on_and_rolled_back(pool, opened):
    with pytest.raises(ZeroDivisionError), pool.connection() as connection:
        connection.execute("DELETE FROM item")
        1 / 0  # noqa: B018
    with pool.connection() as connection:
        assert len(view(connection)["rows"]) == 3
    assert (pool.discarded, len(opened)) == (0, 1)


def test_an_error_in_the_reset_costs_the_connection_and_not_the_caller(path):
    class Stubborn(sqlite3.Connection):
        def rollback(self):
            raise sqlite3.OperationalError("disk I/O error")

    with CleanPool(
        lambda: sqlite3.connect(path, check_same_thread=False, factory=Stubborn), 1
    ) as pool:
        for expected in (1, 2):
            with pool.connection() as connection:
                connection.execute("DELETE FROM item")
            assert pool.discarded == expected


def test_what_was_committed_stays(pool):
    with pool.connection() as connection:
        connection.execute("INSERT INTO item (name) VALUES ('d')")
        connection.commit()
    with pool.connection() as connection:
        assert len(view(connection)["rows"]) == 4
    assert pool.discarded == 0


def test_threads_share_few_connections_and_never_one_at_a_time(path):
    lock, inside, opened, errors = threading.Lock(), set(), [], []

    def connect():
        opened.append(sqlite3.connect(path, check_same_thread=False, timeout=20))
        return opened[-1]

    def work(number):
        try:
            for turn in range(15):
                with pool.connection(timeout=20) as connection:
                    with lock:
                        assert connection not in inside
                        inside.add(connection)
                    connection.execute("CREATE TEMP TABLE mine (x)")  # fails if one is left
                    if turn % 5 == number % 5:
                        connection.execute("PRAGMA case_sensitive_like = 1")
                    with lock:
                        inside.remove(connection)
        except BaseException as error:
            errors.append(error)

    with CleanPool(connect, 3) as pool:
        threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        assert not errors
        assert pool.discarded == 24 and 24 <= len(opened) <= 27


def test_waiting_is_limited_and_the_place_is_given_back(pool):
    with pool.connection(), pytest.raises(PoolBusy), pool.connection(timeout=0.01):
        pass
    with pool.connection(timeout=0) as connection:
        assert not connection.in_transaction


def test_an_error_of_connect_frees_the_place():
    answers = [sqlite3.OperationalError("no such file"), None]

    def connect():
        error = answers.pop(0)
        if error:
            raise error
        return sqlite3.connect(":memory:", check_same_thread=False)

    with CleanPool(connect, 1) as pool:
        with pytest.raises(sqlite3.OperationalError, match="no such file"), pool.connection():
            pass
        with pool.connection(timeout=0) as connection:
            assert connection.execute("SELECT 1").fetchone() == (1,)


def test_closing(path, opened):
    def connect():
        opened.append(sqlite3.connect(path, check_same_thread=False))
        return opened[-1]

    pool = CleanPool(connect, 2)
    with pool.connection() as one, pool.connection():
        pool.close()
        assert one.execute("SELECT 1").fetchone() == (1,)  # its user may finish
    with pytest.raises(RuntimeError, match="closed"), pool.connection():
        pass
    assert len(opened) == 2


def test_bad_arguments():
    with pytest.raises(ValueError, match="size"):
        CleanPool(lambda: sqlite3.connect(":memory:"), 0)
    with pytest.raises(ValueError, match="plain"):
        CleanPool(lambda: sqlite3.connect(":memory:"), 1, pragmas=["foreign_keys = 1"])

    def halfway():
        connection = sqlite3.connect(":memory:", isolation_level=None)
        connection.execute("BEGIN")
        return connection

    with (
        CleanPool(halfway, 1) as pool,
        pytest.raises(ValueError, match="transaction"),
        pool.connection(),
    ):
        pass
