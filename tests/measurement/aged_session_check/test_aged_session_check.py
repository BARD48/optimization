from contextlib import contextmanager, nullcontext

import pytest

from velopt.database._postgres import scratch, unavailable
from velopt.measurement import aged_vs_fresh, change_point
from velopt.measurement.aged_session_check import baseline
from velopt.measurement.aged_session_check.example import SimulatedServer


@pytest.mark.parametrize("slow_from", [1, 2, 6, 15, 18])
def test_a_planted_change_is_named_exactly(slow_from):
    server = SimulatedServer(slow_from)
    if slow_from == 1:  # slow at once: fresh sessions are as slow, so nothing changed
        report = aged_vs_fresh(server.session, server.run, clock=server.clock)
        assert report.changed_at is None and report.usable_as_baseline
        return
    report = aged_vs_fresh(server.session, server.run, clock=server.clock)
    assert report.changed_at == slow_from and not report.usable_as_baseline
    usual = baseline.fresh_only(server.session, server.run, clock=server.clock)
    assert usual.changed_at is None and usual.fresh_median == pytest.approx(report.fresh_median)


def test_single_and_scattered_outliers_are_no_change():
    assert change_point(1.0, [1, 1, 9, 1, 1, 1, 1, 1]) is None
    assert change_point(1.0, [9, 1, 1, 1, 9, 1, 1, 1, 9]) is None
    assert change_point(1.0, [1, 1, 9, 9, 1, 1, 1, 1]) is None  # passed by
    assert change_point(1.0, [1, 1, 1, 1, 1, 1, 9]) is None  # too late to say
    assert change_point(1.0, [1, 1, 2, 2, 1, 2, 2, 2]) == 3


def test_faster_with_age_is_a_change_too():
    assert change_point(1.0, [1, 1, 0.1, 0.1, 0.1]) == 3


def test_the_mark_finds_a_change_that_time_does_not_show():
    def run(session):
        session.append(1)

    @contextmanager
    def session():
        yield []

    ticks = iter(range(1000))
    report = aged_vs_fresh(
        session,
        run,
        mark=lambda s: "generic" if len(s) > 5 else "custom",
        clock=lambda: float(next(ticks)),
    )
    assert report.changed_at is None and report.mark_changed_at == 6
    assert not report.usable_as_baseline


def test_sessions_are_closed_also_after_an_error():
    closed = []

    @contextmanager
    def session():
        try:
            yield
        finally:
            closed.append(1)

    def fail(_):
        raise OSError("gone")

    with pytest.raises(OSError):
        aged_vs_fresh(session, fail)
    assert closed == [1]


def test_bad_settings_are_refused():
    with pytest.raises(ValueError):
        aged_vs_fresh(lambda: nullcontext(), lambda _: None, repetitions=2)
    with pytest.raises(ValueError):
        aged_vs_fresh(lambda: nullcontext(), lambda _: None, fresh_sessions=0)
    for options in ({"ratio": 1}, {"window": 0}):
        with pytest.raises(ValueError):
            change_point(1.0, [1.0], **options)


@pytest.mark.postgres
@pytest.mark.skipif(unavailable() is not None, reason=str(unavailable()))
def test_a_real_session_that_switches_to_the_generic_plan():
    query = "SELECT count(note) FROM job WHERE status = %s"

    def mark(connection):
        row = connection.execute(
            "SELECT coalesce(sum(generic_plans), 0) > 0 FROM pg_prepared_statements"
            " WHERE statement LIKE 'SELECT count(note)%'"
        ).fetchone()
        return "generic" if row[0] else "custom"

    with scratch() as place:
        with place.connect() as connection:
            # One status on 9 rows of 10, a thousand rare ones: the plan for all looks cheap.
            connection.execute(
                "CREATE TABLE job AS SELECT n AS id, repeat('x', 50) AS note,"
                " CASE WHEN n % 10 = 0 THEN 'rare-' || (n / 10 % 1000) ELSE 'done' END AS status"
                " FROM generate_series(1, 30000) n"
            )
            connection.execute("CREATE INDEX ON job (status)")
            connection.execute("VACUUM ANALYZE job")
        report = aged_vs_fresh(
            place.connect,
            lambda c: c.execute(query, ("done",), prepare=True).fetchall(),
            repetitions=10,
            fresh_sessions=2,
            mark=mark,
        )
        assert report.mark_changed_at == 6
        assert place.none_left()
