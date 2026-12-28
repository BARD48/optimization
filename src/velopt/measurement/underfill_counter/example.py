"""An index that filters late, a rare group, and a group that is really small."""

from __future__ import annotations

from functools import partial

from velopt.measurement.underfill_counter import UnderfillCounter, baseline
from velopt.measurement.underfill_counter.benchmark import ASKED, LateFilterIndex


def main() -> None:
    index = LateFilterIndex(rows=5_000)
    cases = {"common group": 0, "rare group": 5, "group of four rows": 8}
    print(f"{ASKED} results are asked for each time")
    for name, group in cases.items():
        usual, counter = baseline.EmptyCounter(), UnderfillCounter(sample=5, max_checks=1000)
        shortest = ASKED
        for start in range(0, 5_000, 25):
            found = index.search(0 if group == 8 else start, group, ASKED)
            usual.record(ASKED, len(found))
            counter.record(ASKED, len(found), partial(index.count, group))
            shortest = min(shortest, len(found))
        report = counter.report()
        estimate = report.underfilled_estimate
        print(
            f"  {name:<19} matches {index.count(group, 5_000):>4}, fewest returned {shortest:>2}, "
            f"short {report.short:>3} of {report.searches}, checked {report.checked:>2}, "
            f"underfilled about {0 if estimate is None else estimate:.0f}"
        )


if __name__ == "__main__":
    main()
