"""Keeps a copy of a collection up to date by reading only its changes.

The copy remembers up to which position of the source's history it is complete. That position is
saved when a run has ended well and never earlier, and it is read from the source *before* the run,
so whatever changes meanwhile is read again by the next one. When the source no longer knows the
position, or it belongs to another source, everything is listed once more.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, MutableMapping
from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar

T = TypeVar("T")


class CheckpointExpired(Exception):
    """Raised by a source that cannot tell the changes since a position any more."""


@dataclass(frozen=True, slots=True)
class Change(Generic[T]):
    """The new ``value`` of an item, or its deletion."""

    id: str
    value: T | None = None
    deleted: bool = False


class ChangeSource(Protocol, Generic[T]):
    """What a source has to offer. Errors it raises go to the caller of the sync."""

    def identity(self) -> str:
        """Names the collection and its history. Another value after a restore or a rebuild."""
        ...

    def position(self) -> str:
        """The present end of the history."""
        ...

    def list_all(self) -> Iterable[tuple[str, T]]:
        """Every item. Items that change during the listing may or may not be up to date."""
        ...

    def changes(self, since: str) -> Iterable[Change[T]]:
        """All changes after ``since``, oldest first, or :class:`CheckpointExpired`."""
        ...


@dataclass(frozen=True, slots=True)
class SyncCheckpoint:
    source: str
    position: str


@dataclass(frozen=True, slots=True)
class SyncReport:
    full: bool
    #: Why all was listed: ``"no checkpoint"``, ``"another source"``, ``"expired"``; else empty.
    reason: str
    read: int  #: items and changes received from the source
    deleted: int  #: items removed from the copy
    checkpoint: SyncCheckpoint


def sync_changes(
    source: ChangeSource[T],
    copy: MutableMapping[str, T],
    checkpoint: SyncCheckpoint | None,
    save: Callable[[SyncCheckpoint], object],
) -> SyncReport:
    """Bring ``copy`` up to date and save the new checkpoint.

    ``checkpoint`` is what ``save`` got at the end of the last run, or ``None`` when there is none
    or it cannot be trusted. ``save`` is called once, after everything has been applied. If the run
    ends early for any reason, the old checkpoint stays valid and the next run repeats the work;
    applying a change twice does no harm.

    One run at a time for each copy.
    """
    identity = source.identity()
    reached = SyncCheckpoint(identity, source.position())  # before reading, see above
    read = deleted = 0
    if checkpoint is None:
        reason = "no checkpoint"
    elif checkpoint.source != identity:
        reason = "another source"
    else:
        reason = ""
        try:
            for change in source.changes(checkpoint.position):
                read += 1
                if not change.deleted:
                    copy[change.id] = change.value  # type: ignore[assignment]
                elif change.id in copy:
                    del copy[change.id]
                    deleted += 1
        except CheckpointExpired:
            reason = "expired"
    if reason:
        seen = set()
        for item, value in source.list_all():
            read += 1
            seen.add(item)
            copy[item] = value
        # Only after the last page: a listing that broke off says nothing about what is missing.
        for item in [item for item in copy if item not in seen]:
            del copy[item]
            deleted += 1
    save(reached)
    return SyncReport(bool(reason), reason, read, deleted, reached)
