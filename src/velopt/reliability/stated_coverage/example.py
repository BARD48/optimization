"""Sign-ups: a fast store that keeps thirty days, and an archive that counts a bit differently."""

from __future__ import annotations

from datetime import date, timedelta

from velopt.reliability.stated_coverage import Period, Source, measure, render

TODAY = date(2030, 6, 1)


def main() -> None:
    switched_off: dict[str, str | None] = {"fast": None, "archive": None}
    fast = Source(
        "fast store",
        read=lambda period: 4 * (period.end - period.start).days,
        since=lambda: TODAY - timedelta(days=30),
        unusable=lambda: switched_off["fast"],
    )
    archive = Source(
        "archive",
        read=lambda period: 5 * (period.end - period.start).days,
        since=lambda: TODAY - timedelta(days=90),
        unusable=lambda: switched_off["archive"],
    )
    week = Period(TODAY - timedelta(days=7), TODAY)
    year = Period(TODAY - timedelta(days=365), TODAY)
    print(render(measure([fast, archive], week), "Sign-ups"))
    print(render(measure([fast, archive], year), "Sign-ups"))
    print(render(measure([fast, archive], year, short="cut"), "Sign-ups"))
    switched_off["fast"] = "switched off"
    print(render(measure([fast, archive], week), "Sign-ups"))
    switched_off["archive"] = "not configured"
    print(render(measure([fast, archive], week), "Sign-ups"))


if __name__ == "__main__":
    main()
