"""A queue in which tenants take turns, and within a tenant its flows, and within a flow the items.

In a first-in, first-out queue, whoever sends a thousand jobs at once owns the queue until they are
done. Taking turns changes who is next and nothing else: a tenant with one job waits for at most one
job of each other tenant, however many those have sent.
"""

from __future__ import annotations

from collections import OrderedDict, deque
from collections.abc import Hashable
from typing import Generic, TypeVar

T = TypeVar("T")


class FairQueue(Generic[T]):
    """Round robin over tenants, then over the flows of the tenant, then first in, first out.

    ``push`` and ``pop`` are O(1). A tenant without items is not in the queue at all, so the queue
    does not grow with the tenants it has seen; one that comes back starts at the end of the round.
    Not thread-safe: use it from one event loop, or under a lock.
    """

    def __init__(self) -> None:
        # The first tenant is the next one to serve, and its first flow the one served then.
        self._tenants: OrderedDict[Hashable, OrderedDict[Hashable, deque[T]]] = OrderedDict()
        self._size = 0

    def __len__(self) -> int:
        return self._size

    @property
    def tenants(self) -> int:
        """How many tenants have items waiting."""
        return len(self._tenants)

    def push(self, item: T, tenant: Hashable, flow: Hashable = None) -> None:
        """Add ``item`` behind the others of its tenant and flow (a user, a session, a file)."""
        flows = self._tenants.get(tenant)
        if flows is None:
            flows = self._tenants[tenant] = OrderedDict()
        line = flows.get(flow)
        if line is None:
            line = flows[flow] = deque()
        line.append(item)
        self._size += 1

    def pop(self) -> T:
        """Remove and return the next item. Raises ``IndexError`` if there is none."""
        if not self._size:
            raise IndexError("pop from an empty queue")
        tenant, flows = next(iter(self._tenants.items()))
        flow, line = next(iter(flows.items()))
        item = line.popleft()
        self._size -= 1
        # Whoever was served goes to the end of its round, or leaves if nothing is left.
        if line:
            flows.move_to_end(flow)
        else:
            del flows[flow]
        if flows:
            self._tenants.move_to_end(tenant)
        else:
            del self._tenants[tenant]
        return item
