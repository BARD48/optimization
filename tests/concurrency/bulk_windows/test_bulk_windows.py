import asyncio
import random
from datetime import UTC, datetime, time, timedelta, timezone, tzinfo

import pytest

from velopt.concurrency.bulk_windows import BulkSchedule, BulkWindow

HOUR, MINUTE = timedelta(hours=1), timedelta(minutes=1)


class Changing(tzinfo):
    """Two hours ahead of UTC in summer and one in winter; the tests need no zone database.

    Spring: 2030-03-31, 02:00 becomes 03:00. Autumn: 2030-10-27, 03:00 becomes 02:00 again.
    """

    SPRING, AUTUMN = datetime(2030, 3, 31, 1), datetime(2030, 10, 27, 1)  # in UTC

    def _summer(self, utc):
        return self.SPRING <= utc < self.AUTUMN

    def fromutc(self, moment):
        utc = moment.replace(tzinfo=None)
        local = utc + (2 if self._summer(utc) else 1) * HOUR
        again = self.AUTUMN <= utc < self.AUTUMN + HOUR
        return local.replace(tzinfo=self, fold=int(again))

    def utcoffset(self, moment):
        local = moment.replace(tzinfo=None, fold=0)
        as_summer, as_winter = (self._summer(local - n * HOUR) for n in (2, 1))
        summer = as_summer if moment.fold else as_winter  # differ in the skipped hour only ...
        if as_summer and not as_winter:  # ... and in the one that comes twice
            summer = not moment.fold
        elif as_winter and not as_summer:
            summer = bool(moment.fold)
        return (2 if summer else 1) * HOUR

    def dst(self, moment):
        return self.utcoffset(moment) - HOUR

    def tzname(self, moment):
        return "changing"


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def schedule_at(now, *windows, zone=UTC):
    clock = Clock(now)
    return BulkSchedule(windows, zone=zone, clock=clock), clock


def at(day, hour, minute=0, zone=UTC):
    """A moment in May 2030; the 6th is a Monday."""
    return datetime(2030, 5, day, hour, minute, tzinfo=zone)


def test_hours_within_a_day_and_across_midnight():
    day, night = BulkWindow(time(12), time(14)), BulkWindow(time(22), time(5, 30))
    schedule, clock = schedule_at(at(6, 0), day, night)
    open_hours = set()
    for minute in range(24 * 60):
        clock.now = at(6, 0) + minute * MINUTE
        if schedule.is_open():
            open_hours.add(minute)
    expected = {*range(330), *range(720, 840), *range(1320, 1440)}
    assert open_hours == expected


def test_days_are_those_on_which_the_window_begins():
    friday_night = BulkWindow(time(22), time(6), days=[4])
    schedule, clock = schedule_at(at(10, 23), friday_night)  # the 10th is a Friday
    assert schedule.is_open()
    clock.now = at(11, 5, 59)
    assert schedule.is_open()
    clock.now = at(11, 6)
    assert not schedule.is_open()
    clock.now = at(11, 23)
    assert not schedule.is_open() and schedule.next_opening() == at(17, 22)
    clock.now = at(10, 3)
    assert not schedule.is_open() and schedule.next_opening() == at(10, 22)


def test_equal_times_are_a_whole_day():
    schedule, clock = schedule_at(at(11, 9), BulkWindow(time(9), time(9), days=[5]))
    assert schedule.is_open()
    clock.now = at(12, 8, 59)
    assert schedule.is_open()
    clock.now = at(12, 9)
    assert not schedule.is_open() and schedule.next_opening() == at(18, 9)


def test_the_hours_are_those_of_the_zone():
    zone = timezone(timedelta(hours=-5))
    mondays = BulkWindow(time(20), time(22), days=[0])
    schedule, clock = schedule_at(at(6, 2), mondays, zone=zone)
    assert not schedule.is_open()  # Monday in UTC, but 21:00 on Sunday there
    opening = schedule.next_opening()
    assert opening == at(6, 20, zone=zone) == at(7, 1) and opening.utcoffset() == -5 * HOUR
    clock.now = at(7, 2)
    assert schedule.is_open()  # Tuesday in UTC, and 21:00 on Monday there


def test_an_hour_that_is_skipped():
    zone = Changing()
    window = BulkWindow(time(2, 30), time(4))
    schedule, clock = schedule_at(datetime(2030, 3, 31, 0, tzinfo=UTC), window, zone=zone)
    assert not schedule.is_open()  # 01:00
    opening = schedule.next_opening()  # there is no 02:30 on this day, the clock jumps over it
    jump = datetime(2030, 3, 31, 1, tzinfo=UTC)
    assert opening == jump and opening.hour == 3
    clock.now = jump - timedelta(seconds=1)
    assert not schedule.is_open()
    clock.now = jump
    assert schedule.is_open()
    clock.now = datetime(2030, 3, 31, 2, tzinfo=UTC)
    assert not schedule.is_open()  # 04:00


def test_a_window_that_falls_out_altogether():
    window = BulkWindow(time(2, 10), time(2, 50), days=[6])
    zone = Changing()
    schedule, _ = schedule_at(datetime(2030, 3, 30, 12, tzinfo=UTC), window, zone=zone)
    assert schedule.next_opening() == datetime(2030, 4, 7, 2, 10, tzinfo=zone)


def test_an_hour_that_comes_twice():
    zone, clock_shows = Changing(), []
    window = BulkWindow(time(1), time(2, 30))
    start = datetime(2030, 10, 26, 23, tzinfo=UTC)  # 01:00
    schedule, clock = schedule_at(start, window, zone=zone)
    for minute in range(0, 240, 10):
        clock.now = start + minute * MINUTE
        if schedule.is_open():
            clock_shows.append((minute, f"{clock.now.astimezone(zone):%H:%M}"))
    assert clock_shows[0] == (0, "01:00") and clock_shows[8] == (80, "02:20")
    assert clock_shows[9:] == [(120, "02:00"), (130, "02:10"), (140, "02:20")]
    clock.now = start + 90 * MINUTE  # 02:30 for the first time
    opening = schedule.next_opening()
    assert (opening.hour, opening.minute, opening.fold) == (2, 0, 1)
    # Python never calls a time in a repeated hour equal to one in another zone (PEP 495).
    assert opening.astimezone(UTC) == start + 120 * MINUTE


def test_the_next_opening_is_the_first_open_minute():
    zone, pick = Changing(), random.Random(3)
    for _ in range(25):
        windows = [
            BulkWindow(
                time(pick.randrange(24), pick.choice([0, 30])),
                time(pick.randrange(24), pick.choice([0, 30])),
                days=pick.sample(range(7), pick.randint(1, 7)),
            )
            for _ in range(pick.randint(1, 2))
        ]
        month, day = pick.choice([(3, 30), (3, 31), (10, 26), (10, 27), (6, 5)])
        start = datetime(2030, month, day, pick.randrange(24), 7, tzinfo=UTC)
        schedule, clock = schedule_at(start, *windows, zone=zone)
        opening = schedule.next_opening()
        clock.now = start
        while not schedule.is_open() and clock.now < start + timedelta(days=15):
            clock.now += MINUTE if clock.now.minute % 30 else 30 * MINUTE
        assert opening.astimezone(UTC) == clock.now


def test_a_pause_with_and_without_an_end():
    schedule, clock = schedule_at(at(6, 1), BulkWindow(time(0), time(6)))
    schedule.pause()
    assert not schedule.is_open() and schedule.next_opening() is None
    schedule.resume()
    assert schedule.is_open() and schedule.next_opening() == at(6, 1)
    schedule.pause(until=at(6, 3))
    assert not schedule.is_open() and schedule.next_opening() == at(6, 3)
    clock.now = at(6, 3)
    assert schedule.is_open()
    schedule.pause(until=at(6, 12))
    assert schedule.next_opening() == at(7, 0)


def test_an_override_ends_by_itself_and_gives_way_to_a_pause():
    schedule, clock = schedule_at(at(6, 10), BulkWindow(time(0), time(6)))
    assert not schedule.is_open()
    assert schedule.override(2 * HOUR) == at(6, 12)
    assert schedule.is_open() and schedule.next_opening() == at(6, 10)
    clock.now = at(6, 11, 59)
    assert schedule.is_open()
    schedule.pause(until=at(6, 11, 59) + timedelta(seconds=30))
    assert not schedule.is_open()
    assert schedule.next_opening() == at(6, 11, 59) + timedelta(seconds=30)
    clock.now = at(6, 12)
    assert not schedule.is_open() and schedule.next_opening() == at(7, 0)
    schedule.override(HOUR)
    schedule.override(timedelta(0))
    assert not schedule.is_open()


def test_no_window_is_never_open():
    schedule, _ = schedule_at(at(6, 10))
    assert not schedule.is_open() and schedule.next_opening() is None
    schedule.override(HOUR)
    assert schedule.is_open()


def test_waiting_starts_in_time_notices_changes_and_leaves_running_work_alone():
    async def main():
        schedule, clock = schedule_at(at(6, 21, 58, UTC), BulkWindow(time(22), time(22, 10)))
        log, slept = [], []

        async def sleep(seconds):
            slept.append(seconds)
            clock.now += timedelta(seconds=seconds)
            if len(slept) == 9:
                schedule.override(HOUR)
            await asyncio.sleep(0)

        async def work():
            for piece in range(4):
                await schedule.wait_until_open(sleep=sleep, check_every=50)
                log.append((piece, f"{clock.now:%H:%M:%S}"))
                clock.now += 8 * MINUTE  # the second piece runs past the end of the window
                log.append((piece, "done"))

        await asyncio.wait_for(work(), 5)
        assert log[:4] == [(0, "22:00:00"), (0, "done"), (1, "22:08:00"), (1, "done")]
        assert slept[:3] == [50, 50, 20] and slept[3:] == [50] * 6
        assert log[4:] == [(2, "22:21:00"), (2, "done"), (3, "22:29:00"), (3, "done")]

    asyncio.run(main())


def test_wrong_arguments():
    with pytest.raises(ValueError, match="days"):
        BulkWindow(time(1), time(2), days=[])
    with pytest.raises(ValueError, match="days"):
        BulkWindow(time(1), time(2), days=[7])
    with pytest.raises(ValueError, match="zone"):
        BulkWindow(time(1, tzinfo=UTC), time(2))
    schedule, clock = schedule_at(at(6, 1))
    with pytest.raises(ValueError, match="negative"):
        schedule.override(-HOUR)
    with pytest.raises(ValueError, match="without a zone"):
        schedule.pause(until=datetime(2030, 1, 1))
    clock.now = datetime(2030, 1, 1)
    with pytest.raises(ValueError, match="without a zone"):
        schedule.is_open()
    with pytest.raises(ValueError, match="check_every"):
        asyncio.run(schedule.wait_until_open(check_every=0))
