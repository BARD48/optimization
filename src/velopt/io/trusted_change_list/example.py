"""Two sources with the same changes: one keeps its dates, the other never touches them."""

from __future__ import annotations

from datetime import UTC, datetime

from velopt.io.trusted_change_list import ChangeListTrust

HOUR = 3600.0
START = 1_700_000_000.0


def main() -> None:
    trust = ChangeListTrust(min_sample=10, min_changes=2)
    written = dict.fromkeys(range(5), "2023-01-01T08:00:00Z")
    last_fetch = START
    for day in range(1, 9):
        now = START + day * 24 * HOUR
        changed = day % 5  # one page changes each day, an hour before the visit
        stated = {"honest": dict(written), "careless": dict(written)}
        moment = datetime.fromtimestamp(now - HOUR, UTC).isoformat()
        stated["honest"][changed] = moment
        for source, dates in stated.items():
            fetched = []
            for page, date in dates.items():
                if trust.must_fetch(source, date, last_fetch, now):
                    fetched.append(page)
                    trust.learn(source, date, last_fetch, changed=page == changed)
            print(f"day {day}, {source:8} trusted: {trust.trusts(source)!s:5} fetched: {fetched}")
        last_fetch = now


if __name__ == "__main__":
    main()
