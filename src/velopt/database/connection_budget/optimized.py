"""An executable connection budget: what a deployment can open against what it may open.

Pool sizes are chosen one at a time, by different people, and each looks harmless. The server
counts the sum: maximum of the pool, times the processes of a replica, times the replicas, plus
the connections opened outside any pool. When the sum is above a limit, nothing happens until
the first busy day. Written down as data, it can be checked in a test, before the release.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Use:
    """One kind of process and the connections it can have at most."""

    name: str
    #: The maximum size of its pool, in one process.
    ceiling: int
    #: Processes of this kind in one replica (workers of a server, for example).
    processes: int = 1
    replicas: int = 1
    #: Connections of one process outside the pool: a listener, a lock session, a migration.
    single: int = 0
    #: The database role it logs in with, if roles have limits of their own.
    role: str | None = None

    def __post_init__(self) -> None:
        if min(self.ceiling, self.processes, self.replicas, self.single) < 0:
            raise ValueError(f"{self.name}: a number of connections cannot be negative")

    @property
    def total(self) -> int:
        return (self.ceiling + self.single) * self.processes * self.replicas


@dataclass(frozen=True)
class Budget:
    """What the server allows. ``roles`` holds the limits of roles that have one."""

    #: ``max_connections`` of the server, or the size of the pooler in front of it.
    server: int
    #: Places the programs must leave free: those the server reserves, monitoring, an operator.
    reserved: int = 3
    roles: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if min(self.reserved, *self.roles.values(), 0) < 0:
            raise ValueError("a limit cannot be negative")
        if self.server <= self.reserved:
            raise ValueError("the server must allow more connections than are reserved")


@dataclass(frozen=True)
class Finding:
    """A limit that can be exceeded, and who contributes most to it."""

    limit: str
    allowed: int
    needed: int
    #: ``(name, connections)``, the largest first.
    largest: tuple[tuple[str, int], ...]

    def __str__(self) -> str:
        shares = ", ".join(f"{name} {count}" for name, count in self.largest)
        return (
            f"{self.limit}: {self.needed} connections possible, {self.allowed} allowed"
            f" ({self.needed - self.allowed} too many); largest: {shares}"
        )


def check_budget(uses: Iterable[Use], budget: Budget, *, name_largest: int = 3) -> list[Finding]:
    """Every limit the deployment can exceed, the server's first; an empty list is good news.

    The sum counts every pool at its maximum at the same time. That is rare, and it is exactly
    what happens when the database is slow and everybody waits. Raises ``ValueError`` when two
    uses have the same name, because one of them would hide in the report.
    """
    if name_largest < 1:
        raise ValueError("name_largest must be at least 1")
    everything = list(uses)
    names = [use.name for use in everything]
    if len(set(names)) != len(names):
        twice = sorted({name for name in names if names.count(name) > 1})
        raise ValueError(f"used twice: {', '.join(twice)}")
    groups = [("server", budget.server - budget.reserved, everything)]
    groups += [
        (f"role {role}", allowed, [use for use in everything if use.role == role])
        for role, allowed in sorted(budget.roles.items())
    ]
    findings = []
    for limit, allowed, members in groups:
        needed = sum(use.total for use in members)
        if needed > allowed:
            ranked = sorted(members, key=lambda use: (-use.total, use.name))[:name_largest]
            shares = tuple((use.name, use.total) for use in ranked if use.total)
            findings.append(Finding(limit, allowed, needed, shares))
    return findings
