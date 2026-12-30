"""Read this process, then add up a group of workers that share most of their pages."""

from __future__ import annotations

from velopt.measurement.process_memory import baseline, parse_linux, process_memory, total
from velopt.measurement.process_memory.benchmark import worker_group


def _text(value: int | None) -> str:
    return "not reported here" if value is None else f"{value / 2**20:,.1f} MiB"


def main() -> None:
    now = process_memory()
    print("this process")
    for name in ("rss", "peak_rss", "pss", "private", "swap"):
        print(f"  {name:<9} {_text(getattr(now, name))}")
    group = worker_group(processes=8, shared_kib=200_000, private_kib=10_000)
    snapshots = [parse_linux(status, rollup) for status, rollup in group.files]
    print("8 workers that share 200,000 KiB and own 10,000 KiB each (made-up /proc files)")
    print(f"  really held     {_text(group.truth)}")
    print(f"  RSS added up    {_text(baseline.total(status for status, _ in group.files))}")
    print(f"  PSS added up    {_text(total(snapshots))}")


if __name__ == "__main__":
    main()
