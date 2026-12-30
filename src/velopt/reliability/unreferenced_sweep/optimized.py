"""Delete objects that no record names, without ever deleting one that is still needed.

A job writes an object first and the record that names it afterwards. In between, the object looks
exactly like garbage. So only objects older than a grace period are touched, each is looked up once
more right before it goes, and a list of records that cannot be right stops the whole sweep.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class StoredObject:
    name: str
    size: int
    #: When it was written last, in seconds of the sweep's clock.
    modified: float


class ObjectStore(Protocol):
    """What the sweep needs of a store: an object store, a folder, a table."""

    def page(self, prefix: str, token: str | None) -> tuple[Sequence[StoredObject], str | None]:
        """Some of the objects whose names begin with ``prefix``, and the token of the next page.

        ``token`` is ``None`` for the first page, and so is the returned one after the last.
        """

    def modified(self, name: str) -> float | None:
        """When the object was written last, or ``None`` if there is none."""

    def delete(self, name: str) -> None:
        """Delete it. An object that is already gone is no error."""


class RecordsUnusable(RuntimeError):
    """The records could not be read, or name nothing under the prefix. Nothing was deleted."""


@dataclass
class UnreferencedReport:
    dry_run: bool
    listed: int = 0  #: objects seen under the prefix
    referenced: int = 0  #: among them, those that a record names
    young: int = 0  #: not named, but within the grace period
    found: list[StoredObject] = field(default_factory=list)  #: not named and old enough
    deleted: list[str] = field(default_factory=list)
    #: Found, but named, written anew or gone by the time of the second look.
    spared: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)  #: name -> error; still there
    more: bool = False  #: the limit was reached; the rest was not looked at

    @property
    def found_bytes(self) -> int:
        return sum(found.size for found in self.found)


def sweep_unreferenced(
    store: ObjectStore,
    names_in_records: Callable[[], Iterable[str]],
    is_named: Callable[[str], bool],
    *,
    prefix: str,
    grace: float,
    limit: int = 1000,
    dry_run: bool = True,
    clock: Callable[[], float] = time.time,
) -> UnreferencedReport:
    """Find the objects under ``prefix`` that no record names, and delete them if not ``dry_run``.

    ``names_in_records()`` gives every name the records hold; ``is_named(name)`` asks the records
    for one name, now. ``grace`` is in seconds and must be **longer than the longest job** may take
    from writing an object to committing the record that names it. ``prefix`` must end with ``/``
    and belong to this kind of object alone. At most ``limit`` objects are found in one run.

    Raises :class:`RecordsUnusable` before anything is deleted if the records cannot be read or
    name no object under ``prefix``: then the records are more likely wrong than the store. An
    error while listing is passed on, also before any deletion. An error with a single object is
    noted in ``failed``, and the sweep goes on.
    """
    if not prefix.endswith("/") or prefix.startswith("/"):
        raise ValueError("prefix must be a folder of the store, like 'thumbnails/'")
    if not grace > 0 or limit < 1:
        raise ValueError("grace must be above 0 and limit at least 1")
    try:
        named = {name for name in names_in_records() if name.startswith(prefix)}
    except Exception as error:
        raise RecordsUnusable(f"the records cannot be read: {error}") from error
    if not named:
        raise RecordsUnusable(f"no record names anything under {prefix!r}")

    report = UnreferencedReport(dry_run)
    # Everything is found before anything is deleted, so deleting cannot shift the pages.
    _find(store, named, prefix, clock() - grace, limit, report)
    if not dry_run:
        for found in report.found:
            try:
                if store.modified(found.name) != found.modified or is_named(found.name):
                    report.spared.append(found.name)
                else:
                    store.delete(found.name)
                    report.deleted.append(found.name)
            except Exception as error:
                report.failed[found.name] = f"{type(error).__name__}: {error}"
    return report


def _find(
    store: ObjectStore,
    named: set[str],
    prefix: str,
    before: float,
    limit: int,
    report: UnreferencedReport,
) -> None:
    token: str | None = None
    while True:
        objects, token = store.page(prefix, token)
        for item in objects:
            if not item.name.startswith(prefix):
                continue  # a store that lists more than it was asked for
            report.listed += 1
            if item.name in named:
                report.referenced += 1
            elif item.modified > before:
                report.young += 1
            elif len(report.found) == limit:
                report.more = True
                return
            else:
                report.found.append(item)
        if token is None:
            return
