"""A loader keeps little but needs a lot in between: which line is it?"""

from __future__ import annotations

from pathlib import Path

from velopt.measurement.allocation_profile import allocation_report, baseline


def load(rows: int) -> dict[int, str]:
    lines = [f"{number};name of row {number}" for number in range(rows)]
    return {number: line.partition(";")[2] for number, line in enumerate(lines) if number % 10 == 0}


def main() -> None:
    _, guess = baseline.allocation_report(lambda: load(20_000))
    report = allocation_report(lambda: load(20_000), top=3)
    print(f"rows kept:          {len(report.result):>9,}")
    print(f"size of the result: {guess:>9,} bytes (the dictionary without its strings)")
    print(f"really retained:    {report.retained:>9,} bytes")
    print(f"peak in between:    {report.peak:>9,} bytes")
    print("lines that hold it:")
    for site in report.sites:
        print(
            f"  {Path(site.file).name}:{site.line}  {site.size:,} bytes in {site.blocks:,} blocks"
        )


if __name__ == "__main__":
    main()
