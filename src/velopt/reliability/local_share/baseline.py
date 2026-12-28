"""The usual way: everything depends on the store, and its failure has one of two bad outcomes."""

from __future__ import annotations

import uuid

from velopt.reliability.local_share.optimized import LeaseStore, SharedLease, StoreUnavailable


class StoreOnlyLimiter:
    """Without the store, nobody works, or everybody does (``open_when_down``)."""

    def __init__(
        self,
        store: LeaseStore,
        name: str,
        *,
        limit: int,
        lease_seconds: float = 30.0,
        open_when_down: bool = False,
    ) -> None:
        self._store, self._name, self._limit = store, name, limit
        self._seconds, self._open_when_down = lease_seconds, open_when_down

    def acquire(self) -> SharedLease | None:
        lease = uuid.uuid4().hex
        try:
            taken = self._store.take(self._name, lease, self._limit, self._seconds)
        except StoreUnavailable:
            return SharedLease(lease, local=True) if self._open_when_down else None
        return SharedLease(lease, local=False) if taken else None

    def release(self, lease: SharedLease) -> None:
        if not lease.local:
            self._store.drop(self._name, lease.id)
