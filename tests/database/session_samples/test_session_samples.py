import dataclasses
import threading

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database.session_samples import (  # noqa: E402
    SessionSampler,
    normalise,
    with_statement_totals,
)


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * FROM t WHERE a = 'hunter2' AND b = 4711",
        "select E'it\\'s hunter2', U&'hunter2', X'4711', 4711.5e-3",
        "SELECT $$hunter2$$, $tag$ $$ hunter2 $tag$",
        "SELECT 1 -- hunter2\n /* 4711 /* nested */ hunter2 */",
        "SELECT 'it''s hunter2'",
        "SELECT 'hunter2",  # cut off by the server
        "SELECT $x$ hunter2",
        "SELECT /* hunter2",
        "SELECT 'a\\' || 'hunter2'",
        "SET app.password = hunter2",
        "ALTER ROLE r PASSWORD 'hunter2'",
        "SELECT 1; SET role hunter2",
        "NOTIFY news, 'hunter2'",
    ],
)
def test_no_literal_survives(query):
    result = normalise(query)
    assert "hunter2" not in result and "4711" not in result


def test_what_stays():
    assert normalise('SELECT "Col 1", t2.b\n  FROM t2 WHERE id IN (1, 2,3) AND n = $1') == (
        'SELECT "Col 1", t2.b FROM t2 WHERE id IN (?, ...) AND n = $1'
    )
    assert normalise("BEGIN; UPDATE t SET a = 'x'") == "BEGIN; UPDATE t SET a = ?"
    assert normalise("SET search_path TO x") == "SET search_path ..."
    assert normalise("") == ""
    assert len(normalise("SELECT " + "a, " * 500)) == 300


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class Fake:
    """Answers every sample with the rows it was given, and takes a hundredth of a second."""

    def __init__(self, clock, answers):
        self.clock, self.answers, self.closed, self.autocommit = clock, answers, 0, False

    def execute(self, query, params=None):
        if "pg_stat_activity" not in query:
            return self
        answer = self.answers.pop(0)
        self.clock.now += 0.01
        if isinstance(answer, BaseException):
            raise answer
        self.rows = answer
        return self

    def fetchall(self):
        return self.rows

    def close(self):
        self.closed += 1


class Ticks(threading.Event):
    """An event whose wait moves the clock instead of sleeping."""

    def __init__(self, clock):
        super().__init__()
        self.clock = clock

    def wait(self, timeout=None):
        self.clock.now += timeout
        return self.is_set()


def row(application="a", state="active", wait=None, query="SELECT 1", query_id=None, age=1.0):
    kind = "Lock" if wait else None
    return (application, state, kind, wait, query_id, query, age * 2, age)


def sampled(answers, **options):
    clock = Clock()
    made = []

    def connect():
        made.append(Fake(clock, answers))
        return made[-1]

    sampler = SessionSampler(connect, clock=clock, interval=0.5, **options)
    sampler.run(Ticks(clock), samples=len(answers))
    return sampler, made


def test_samples_add_up_to_seconds_by_what_was_seen():
    waiting = row(wait="tuple", query="SELECT 5", age=3.0)
    idle = row(application="b", state="idle in transaction", age=7.0)
    sampler, made = sampled([[row(), row(), idle], [row(), waiting], [waiting, idle], []])
    report = sampler.report()
    assert (report.samples, report.failed, report.interval) == (4, 0, 0.5)
    assert report.sampling_seconds == pytest.approx(0.04)
    seen = {(g.application, g.activity): g for g in report.groups}
    assert [seen["a", "running"].samples, seen["a", "running"].peak_sessions] == [3, 2]
    assert seen["a", "waiting"].seconds == 1.0 and seen["a", "waiting"].wait_event == "tuple"
    assert seen["b", "idle in transaction"].longest_transaction == 14.0
    assert seen["a", "running"].statement == "SELECT ?"
    assert made[0].autocommit is True and len(made) == 1


def test_a_lost_connection_is_counted_and_replaced_and_its_time_left_out():
    lost = psycopg.OperationalError("contains hunter2")
    sampler, made = sampled([[row()], [row()], lost, [row()], [row()]])
    report = sampler.report()
    assert (report.samples, report.failed, report.last_error) == (4, 1, "OperationalError")
    assert len(made) == 2 and made[0].closed == 1
    assert report.interval == 0.5 and report.longest_gap == 0.5  # not the gap over the loss
    sampler.close()
    assert made[1].closed == 1


def test_groups_are_bounded_and_the_rest_is_counted():
    answers = [[row(query=f"SELECT c{n}") for n in range(10)] for _ in range(3)]
    report = sampled(answers, max_groups=4)[0].report()
    assert len(report.groups) == 4 and report.overflow == 18


def test_hidden_sessions_and_failed_statements():
    hidden = row(state=None, query="<insufficient privilege>")
    failed = row(state="idle in transaction (aborted)", query="SELECT hunter2 frm")
    report = sampled([[hidden, failed, row(query_id=9)]])[0].report()
    assert report.hidden == 1
    assert sorted(g.statement for g in report.groups) == ["SELECT ... (failed)", "SELECT ?"]
    assert {g.query_id for g in report.groups} == {None, 9}


@pytest.mark.parametrize("options", [{"interval": 0}, {"max_groups": 0}, {"statement_seconds": 0}])
def test_bad_settings(options):
    with pytest.raises(ValueError):
        SessionSampler(lambda: None, **options)


class Totals:
    def __init__(self, result):
        self.result = result

    def transaction(self):
        return threading.Lock()  # any context manager

    def execute(self, query, params):
        if isinstance(self.result, BaseException):
            raise self.result
        assert params == ([9],)
        return self

    def fetchall(self):
        return self.result


def test_statement_totals_are_joined_by_query_identifier():
    report = sampled([[row(query_id=9), row(application="other")]])[0].report()
    joined = with_statement_totals(report, Totals([(9, 100, 250.0)]))
    assert [(g.calls, g.total_ms) for g in joined.groups] == [(100, 250.0), (None, None)]
    plain = [dataclasses.replace(g, calls=None, total_ms=None) for g in joined.groups]
    assert plain == list(report.groups)
    assert with_statement_totals(report, Totals(psycopg.errors.UndefinedTable())) is None
