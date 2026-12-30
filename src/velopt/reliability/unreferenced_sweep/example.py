"""A small store with old versions, a running job, and a first run that only looks."""

from __future__ import annotations

from velopt.reliability.unreferenced_sweep import RecordsUnusable, StoredObject, sweep_unreferenced
from velopt.reliability.unreferenced_sweep.benchmark import HOUR, MemoryStore


def main() -> None:
    now = 500 * HOUR
    store = MemoryStore(
        [
            StoredObject("previews/a-1.png", 40_000, now - 300 * HOUR),  # replaced by a-2
            StoredObject("previews/a-2.png", 41_000, now - 200 * HOUR),
            StoredObject("previews/b-1.png", 52_000, now - 90 * HOUR),  # its document is gone
            StoredObject("previews/c-1.png", 38_000, now - 0.1 * HOUR),  # record comes in a moment
            StoredObject("exports/a.zip", 900_000, now - 300 * HOUR),  # not ours to judge
        ]
    )
    records = {"previews/a-2.png"}
    for dry_run in (True, False):
        report = sweep_unreferenced(
            store,
            lambda: records,
            records.__contains__,
            prefix="previews/",
            grace=24 * HOUR,
            dry_run=dry_run,
            clock=lambda: now,
        )
        print("dry run" if dry_run else "\nfor real")
        print(f"  listed {report.listed}, named {report.referenced}, too young {report.young}")
        print(f"  found {len(report.found)} objects, {report.found_bytes:,} bytes")
        print(f"  deleted: {report.deleted or 'nothing'}")
    print(f"\nstill there: {sorted(store.objects)}")
    records.clear()
    try:
        sweep_unreferenced(
            store, lambda: records, records.__contains__, prefix="previews/", grace=1, dry_run=False
        )
    except RecordsUnusable as error:
        print(f"with an empty list of records: refused, {error}")


if __name__ == "__main__":
    main()
