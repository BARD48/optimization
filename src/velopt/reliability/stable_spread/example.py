"""When do 600 jobs with a period of one minute start?"""

from __future__ import annotations

from collections import Counter

from velopt.reliability.stable_spread import baseline, next_run, spread_offset


def main() -> None:
    names = [f"customer-{number}" for number in range(600)]
    now = 1_700_000_005.0
    for title, when in (("full minute", baseline.next_run), ("spread", next_run)):
        starts = Counter(int(when(name, 60, now) % 60) // 10 for name in names)
        print(f"{title}: starts for each ten seconds of the minute")
        for part in range(6):
            count = starts[part]
            print(f"  from {part * 10:>2} s: {count:>3} {'#' * (count // 10)}".rstrip())
    name = names[0]
    print(f"{name}: second {spread_offset(name, 60)} of each minute, on every machine")
    print(f"  with a period of 10 minutes: second {spread_offset(name, 600)}")


if __name__ == "__main__":
    main()
