from datetime import UTC, datetime, timedelta, tzinfo

import pytest

from velopt.reliability.defer_until_quota import Deferred, QuotaDeferral, QuotaExhausted
from velopt.reliability.defer_until_quota.baseline import run_with_retries


class SpringForward(tzinfo):
    """UTC+1, and UTC+2 from 2030-03-31 02:00 local time."""

    def utcoffset(self, moment):
        summer = moment.replace(tzinfo=None) >= datetime(2030, 3, 31, 2)
        return timedelta(hours=2 if summer else 1)

    def dst(self, moment):
        return self.utcoffset(moment) - timedelta(hours=1)

    def fromutc(self, moment):
        summer = moment.replace(tzinfo=None) >= datetime(2030, 3, 31, 1)
        return moment + timedelta(hours=2 if summer else 1)


def at(*parts, tz=UTC):
    return datetime(*parts, tzinfo=tz).timestamp()


def gate(left, now, **options):
    options.setdefault("tz", UTC)
    return QuotaDeferral(left, clock=lambda: now, **options)


def test_only_owners_without_allowance_are_deferred():
    ran = []
    g = gate({"a": 0, "b": 2}.get, at(2030, 5, 5, 23, 59), spread=0)
    outcome = g.run("a", lambda: ran.append("a"))
    assert outcome == Deferred(at(2030, 5, 6), "used up")
    assert g.run("b", lambda: "done") == "done" and ran == []
    assert isinstance(g.run("b", lambda: "x", need=3), Deferred)


def test_a_refusal_of_the_step_defers_and_other_errors_pass():
    g = gate(lambda owner: 1, at(2030, 5, 5), spread=0)

    def refuse():
        raise QuotaExhausted

    assert g.run("a", refuse) == Deferred(at(2030, 5, 6), "used up")
    with pytest.raises(ZeroDivisionError):
        g.run("a", lambda: 1 / 0)


def test_a_day_with_a_clock_change_is_shorter():
    tz = SpringForward()
    g = gate(lambda owner: 0, 0, tz=tz)
    before = g.next_start(at(2030, 3, 30, 12, tz=tz))
    after = g.next_start(before)
    assert before == at(2030, 3, 30, 23) and after == at(2030, 3, 31, 22)
    assert after - before == 23 * 3600


def test_a_named_zone_if_the_system_has_one():
    zoneinfo = pytest.importorskip("zoneinfo")
    try:
        berlin = zoneinfo.ZoneInfo("Europe/Berlin")
    except zoneinfo.ZoneInfoNotFoundError:
        pytest.skip("no time zone data")
    g = gate(lambda owner: 0, 0, tz=berlin)
    start = at(2030, 10, 27, tz=berlin)
    assert g.next_start(start) - start == 25 * 3600


@pytest.mark.parametrize(
    ("now", "start"),
    [
        ((2030, 12, 31, 23), (2031, 1, 1)),
        ((2028, 1, 31), (2028, 2, 1)),
        ((2030, 4, 1), (2030, 5, 1)),
    ],
)
def test_month_periods(now, start):
    assert gate(lambda o: 0, 0, period="month").next_start(at(*now)) == at(*start)


def test_owners_are_spread_the_same_way_every_time():
    now = at(2030, 5, 5, 12)
    g = gate(lambda o: 0, now, spread=600)
    times = [g.check(f"owner-{n}").until - at(2030, 5, 6) for n in range(50)]
    assert times == [g.check(f"owner-{n}").until - at(2030, 5, 6) for n in range(50)]
    assert all(0 <= t < 600 for t in times) and len(set(times)) == 50
    assert max(times) - min(times) > 300


@pytest.mark.parametrize("answer", [None, float("nan"), OSError("down")])
def test_an_unreadable_allowance_has_one_meaning(answer):
    def left(owner):
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert gate(left, 100.0).check("a") is None
    waiting = gate(left, 100.0, when_unreadable="wait", unreadable_wait=60)
    assert waiting.check("a") == Deferred(160.0, "unreadable")


@pytest.mark.parametrize(
    "options",
    [{"period": "week"}, {"when_unreadable": "?"}, {"spread": 86400}, {"unreadable_wait": 0}],
)
def test_bad_options(options):
    with pytest.raises(ValueError):
        QuotaDeferral(lambda o: 1, tz=UTC, **options)


def test_the_baseline_burns_its_attempts():
    tries = []

    def step():
        tries.append(1)
        raise QuotaExhausted

    with pytest.raises(QuotaExhausted):
        run_with_retries(step)
    assert len(tries) == 3 and run_with_retries(lambda: 5) == 5
