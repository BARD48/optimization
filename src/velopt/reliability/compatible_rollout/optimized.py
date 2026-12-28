"""New code meets partitions (tenants, shards, schemas) that have not been migrated yet.

Ask for the version once, before the first statement. A version that is new enough stays so, and is
remembered for good. One that is too old changes soon, and is asked again after a while. No answer
is neither of the two.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field


class SchemaTooOld(RuntimeError):
    """The partition waits for its migration. Nothing has been done; try again later."""

    def __init__(self, partition: str, found: int, needed: int) -> None:
        super().__init__(f"partition {partition!r} has version {found}, this code needs {needed}")
        self.partition, self.found, self.needed = partition, found, needed


class SchemaUnknown(ConnectionError):
    """The version could not be read. The partition may be perfectly fine."""

    def __init__(self, partition: str) -> None:
        super().__init__(f"the version of partition {partition!r} could not be read")
        self.partition = partition


@dataclass(slots=True)
class _Partition:
    lock: threading.Lock = field(default_factory=threading.Lock)
    found: int | None = None
    ask_again_at: float = 0.0


class SchemaGate:
    """Lets work through for the partitions that have at least version ``needs``.

    ``read_version(partition)`` asks the store; whatever it raises becomes :class:`SchemaUnknown`,
    with the reason as its cause. It is called by one thread at a time for each partition, and
    partitions do not wait for each other. A version that is too old is believed for ``recheck``
    seconds. Thread-safe.
    """

    def __init__(
        self,
        read_version: Callable[[str], int],
        needs: int,
        *,
        recheck: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if recheck < 0:
            raise ValueError("recheck must not be negative")
        self._read, self._needs, self._recheck, self._clock = read_version, needs, recheck, clock
        self._ready: set[str] = set()
        self._waiting: dict[str, _Partition] = {}
        self._lock = threading.Lock()

    def check(self, partition: str) -> None:
        """Return if the partition can be used, else raise.

        Raises :class:`SchemaTooOld` or :class:`SchemaUnknown`. Costs one look into a set when the
        partition has passed before.
        """
        if partition in self._ready:
            return
        with self._lock:
            state = self._waiting.setdefault(partition, _Partition())
        with state.lock:
            if partition in self._ready:
                return  # another thread has asked while we waited
            if state.found is None or self._clock() >= state.ask_again_at:
                try:
                    found = self._read(partition)
                except Exception as error:
                    self._settle(partition, state, ready=False)
                    raise SchemaUnknown(partition) from error
                if found >= self._needs:
                    self._settle(partition, state, ready=True)
                    return
                state.found, state.ask_again_at = found, self._clock() + self._recheck
            raise SchemaTooOld(partition, state.found, self._needs)

    def forget(self, partition: str) -> None:
        """Ask again next time, for example after a partition was restored from an old backup."""
        with self._lock:
            self._ready.discard(partition)
            self._waiting.pop(partition, None)

    def _settle(self, partition: str, state: _Partition, *, ready: bool) -> None:
        with self._lock:
            if self._waiting.get(partition) is state:  # else forgotten while we were asking
                del self._waiting[partition]
                if ready:
                    self._ready.add(partition)
