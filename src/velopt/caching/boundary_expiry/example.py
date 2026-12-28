"""A shop closes while its answer is still in the cache."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

from velopt.caching.boundary_expiry import BoundaryCache, Ends
from velopt.caching.boundary_expiry.baseline import LifetimeCache


def main() -> None:
    closes = datetime(2030, 5, 2, 18, 0, tzinfo=timezone(timedelta(hours=2)))
    now = [closes.astimezone(UTC) - timedelta(minutes=20)]

    def is_open(ends: Ends) -> str:
        ends.at(closes)
        return "open" if now[0] < closes else "closed"

    usual: LifetimeCache[str] = LifetimeCache(timedelta(hours=1), clock=lambda: now[0])
    better: BoundaryCache[str] = BoundaryCache(timedelta(hours=1), clock=lambda: now[0])
    print("a shop closes at 18:00 (UTC+2); answers may be kept for one hour")
    print("asked at   lifetime only   with the boundary")
    for minutes in (0, 10, 10, 10):
        now[0] += timedelta(minutes=minutes)
        local = now[0].astimezone(closes.tzinfo)
        print(f"{local:%H:%M}      {usual.get(1, is_open):14}  {better.get(1, is_open)}")
    print(f"the new answer is kept until {better.end_of(1):%H:%M} UTC, its whole lifetime")


if __name__ == "__main__":
    main()
