"""The usual way: list the store, subtract what the records name, delete the difference."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from velopt.reliability.unreferenced_sweep.optimized import ObjectStore, UnreferencedReport


def delete_unnamed(
    store: ObjectStore, names_in_records: Callable[[], Iterable[str]], *, prefix: str
) -> UnreferencedReport:
    """Whatever is not named at this moment goes at once."""
    named = set(names_in_records())
    report = UnreferencedReport(dry_run=False)
    token: str | None = None
    while True:
        objects, token = store.page(prefix, token)
        report.listed += len(objects)
        for item in objects:
            if item.name in named:
                report.referenced += 1
            else:
                store.delete(item.name)
                report.found.append(item)
                report.deleted.append(item.name)
        if token is None:
            return report
