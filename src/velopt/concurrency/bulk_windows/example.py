"""A schedule for the nights, asked at different times."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from velopt.concurrency.bulk_windows import BulkSchedule, BulkWindow


def main() -> None:
    zone = timezone(timedelta(hours=2))
    now = datetime(2030, 5, 3, 17, 0, tzinfo=zone)  # a Friday
    nights = BulkWindow(time(22), time(6))
    weekend = BulkWindow(time(0), time(0), days=[5, 6])
    schedule = BulkSchedule([nights, weekend], zone=zone, clock=lambda: now)

    def show(what: str) -> None:
        opening = schedule.next_opening()
        when = "open" if schedule.is_open() else f"closed until {opening:%A %H:%M}"
        print(f"{now:%A %H:%M}  {what:<28} {when}")

    show("")
    schedule.override(timedelta(minutes=30))
    show("urgent, for 30 minutes")
    now += timedelta(minutes=30)
    show("the override has ended")
    now += timedelta(hours=9)
    show("")
    schedule.pause(until=now + timedelta(hours=1))
    show("paused for an hour")


if __name__ == "__main__":
    main()
