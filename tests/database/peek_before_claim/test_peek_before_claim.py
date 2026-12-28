import random
import sqlite3
import threading

import pytest

from velopt.database import PollingClaimer
from velopt.database.peek_before_claim import baseline

READY = "state = 'waiting' AND run_at <= :now"
CLAIM = """
UPDATE {table} SET state = 'taken'
WHERE id = (SELECT id FROM {table} WHERE {ready} ORDER BY priority DESC, id LIMIT 1)
RETURNING id
"""


class World:
    """A database file, a clock and a list of the statements that were sent."""

    def __init__(self, path):
        self.path = path
        self.now = 0
        self.connections = []
        self.statements = []
        with self.open() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                "CREATE TABLE job (id INTEGER PRIMARY KEY, run_at INTEGER, priority INTEGER,"
                " state TEXT DEFAULT 'waiting')"
            )

    def open(self):
        connection = sqlite3.connect(self.path, timeout=5, check_same_thread=False)
        self.connections.append(connection)
        return connection

    def connect(self):
        connection = self.open()
        connection.set_trace_callback(self.statements.append)
        return connection

    def add(self, *jobs):
        with self.connections[0] as connection:
            connection.executemany("INSERT INTO job (run_at, priority) VALUES (?, ?)", jobs)

    def make(self, kind=PollingClaimer, **options):
        options = {"table": "job", "ready": READY, "claim": CLAIM, **options}
        return kind(self.connect, parameters=lambda: {"now": self.now}, **options)

    def count(self, word):
        return sum(statement.lstrip().startswith(word) for statement in self.statements)


@pytest.fixture
def world(tmp_path):
    place = World(tmp_path / "jobs.db")
    yield place
    for connection in place.connections:
        connection.close()


def test_the_same_jobs_in_the_same_order_as_claiming_every_time(tmp_path):
    pick = random.Random(5)
    jobs = [(pick.randrange(30), pick.randrange(4)) for _ in range(20)]
    results = []
    for number, kind in enumerate((baseline.PlainClaimer, PollingClaimer)):
        world = World(tmp_path / f"{number}.db")
        world.add(*jobs)
        poller, claimed = world.make(kind), []
        for world.now in range(40):
            claimed.append(poller.tick())
        poller.close()
        for connection in world.connections:
            connection.close()
        results.append(claimed)
    assert results[0] == results[1]
    assert sum(row is not None for row in results[1]) == len(jobs)


def test_an_idle_tick_only_asks(world):
    poller = world.make()
    for _ in range(10):
        assert poller.tick() is None
    assert world.count("SELECT EXISTS") == 10
    assert world.count("UPDATE") == world.count("BEGIN") == 0
    assert len(world.connections) == 2  # the test's own and one for all ticks
    world.add((0, 0))
    assert poller.tick() == (1,)
    assert world.count("UPDATE") == 1
    poller.close()


def test_a_job_is_taken_when_it_is_due_and_not_before(world):
    world.add((5, 0))
    poller = world.make()
    for world.now in range(5):
        assert poller.tick() is None
    world.now = 5
    assert poller.tick() == (1,)
    assert poller.tick() is None
    poller.close()


def test_the_pause_grows_while_idle_and_is_short_again_after_work(world):
    poller = world.make(shortest_pause=1, longest_pause=5)
    pauses = [poller.pause]
    for _ in range(4):
        poller.tick()
        pauses.append(poller.pause)
    assert pauses == [1, 2, 4, 5, 5]
    world.add((0, 0))
    poller.tick()
    assert poller.pause == 1
    poller.close()


def test_a_broken_connection_is_replaced_at_the_next_tick(world):
    world.add((0, 0))
    poller = world.make(shortest_pause=1)
    world.now = -1
    assert poller.tick() is None
    world.connections[-1].close()  # the server went away
    world.now = 0
    with pytest.raises(sqlite3.Error):
        poller.tick()
    assert poller.pause == 4  # an error is no reason to ask faster
    assert poller.tick() == (1,)
    assert len(world.connections) == 3
    poller.close()


def test_an_idle_poller_neither_blocks_writers_nor_sees_old_data(world):
    poller = world.make()
    assert poller.tick() is None
    for job in range(1, 4):
        world.add((0, 0))  # would fail or stay unseen if the last question were still open
        assert poller.tick() == (job,)
    poller.close()


def test_a_job_another_worker_took_after_the_question_is_not_taken_twice(world):
    world.add((0, 0))
    rival = sqlite3.connect(world.path)
    world.connections.append(rival)

    def steal(statement):
        if statement.lstrip().startswith("BEGIN"):  # between the question and the claim
            rival.execute("UPDATE job SET state = 'taken'")
            rival.commit()

    def connect():
        connection = world.open()
        connection.set_trace_callback(steal)
        return connection

    poller = PollingClaimer(
        connect, table="job", ready=READY, claim=CLAIM, parameters=lambda: {"now": 0}
    )
    assert poller.tick() is None
    poller.close()


def test_workers_in_parallel_take_every_job_once(world):
    world.add(*((0, n % 3) for n in range(60)))
    taken, errors = [], []

    def work():
        poller = world.make()
        try:
            while True:
                row = poller.tick()
                if row is None:
                    return
                taken.append(row[0])
        except Exception as error:
            errors.append(error)
        finally:
            poller.close()

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    # A worker may stop early when another one was faster; what is left is taken here.
    assert errors == []
    poller = world.make()
    while (row := poller.tick()) is not None:
        taken.append(row[0])
    poller.close()
    assert sorted(taken) == list(range(1, 61))


def test_a_claim_of_several_rows_is_refused_and_rolled_back(world):
    world.add((0, 0), (0, 0))
    poller = world.make(claim="UPDATE {table} SET state = 'taken' WHERE {ready} RETURNING id")
    with pytest.raises(ValueError, match="it took 2"):
        poller.tick()
    waiting = world.connections[0].execute("SELECT count(*) FROM job WHERE state = 'waiting'")
    assert waiting.fetchall() == [(2,)]


def test_a_claim_without_the_condition_is_refused(world):
    with pytest.raises(ValueError, match="must contain"):
        world.make(claim="UPDATE job SET state = 'taken' RETURNING id")


@pytest.mark.parametrize("pauses", [(0, 1), (2, 1), (-1, 1)])
def test_wrong_pauses_are_refused(world, pauses):
    with pytest.raises(ValueError, match="pauses"):
        world.make(shortest_pause=pauses[0], longest_pause=pauses[1])
