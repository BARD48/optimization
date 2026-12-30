"""Follow one page that is quiet, then busy, and see many new pages being spread."""

from __future__ import annotations

from velopt.io.revisit_interval import RevisitPlanner


def main() -> None:
    planner = RevisitPlanner(shortest=1, longest=168, spread=0)  # hours: an hour to a week
    visit = planner.first("https://example.org/news", now=0, interval=24)
    history = [False, False, False, False, False, True, True, True, None, False]
    print("changed?  next visit in")
    for changed in history:
        visit = planner.after(visit, visit.due, changed)
        print(f"{changed!s:9} {visit.interval:6.1f} h")
    spread = RevisitPlanner(shortest=1, longest=168)
    due = [spread.first(f"page-{number}", 0, 24).due for number in range(1000)]
    per_hour = [sum(int(at) == hour for at in due) for hour in range(24)]
    print(f"1000 new pages, visits per hour: from {min(per_hour)} to {max(per_hour)}")


if __name__ == "__main__":
    main()
