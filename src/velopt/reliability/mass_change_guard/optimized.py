"""Decides whether a set of deletions looks like a change or like an accident.

A sync deletes what its source no longer has. When the source is unreachable, half mounted or
answers with an empty page, that is everything. Deletions above a share or a number are therefore
held back, together with a digest of exactly this set. Confirming the digest lets this set pass, and
no other.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DeletionPolicy:
    """Up to ``minimum`` deletions always pass. Above that, both limits apply."""

    max_share: float = 0.2  #: of what exists now
    max_count: int | None = 1000
    minimum: int = 10
    #: Let the same set pass when it is seen a second time in a row (see ``previous`` below).
    confirm_by_repeat: bool = False

    def __post_init__(self) -> None:
        if not 0 <= self.max_share <= 1:
            raise ValueError("max_share must be between 0 and 1")
        if self.minimum < 0 or (self.max_count is not None and self.max_count < 0):
            raise ValueError("minimum and max_count cannot be negative")


@dataclass(frozen=True, slots=True)
class DeletionDecision:
    allowed: bool
    #: ``"within limits"``, ``"confirmed"``, ``"seen twice"``, ``"share"`` or ``"count"``.
    reason: str
    delete: frozenset[str]
    existing: int
    #: Stands for exactly this set. Show it to whoever confirms, and store it as ``previous``.
    digest: str

    def __str__(self) -> str:
        state = "allowed" if self.allowed else "held back"
        return (
            f"{len(self.delete)} of {self.existing} deletions {state} ({self.reason}),"
            f" digest {self.digest}"
        )


def guard_deletions(
    existing: Iterable[str],
    present: Iterable[str],
    policy: DeletionPolicy | None = None,
    *,
    confirmation: str | None = None,
    previous: str | None = None,
) -> DeletionDecision:
    """Compare what we hold with what the source shows, and judge the difference.

    ``existing`` are the ids held now, ``present`` those the source has. ``confirmation`` is a
    digest that a person approved; it is good for the same set only, so a set that has grown since
    then needs a new one. ``previous`` is the digest of the decision before this one, and counts
    only with ``policy.confirm_by_repeat``.

    Nothing is deleted or remembered here: the caller acts on ``allowed`` and stores the digest.
    """
    policy = policy or DeletionPolicy()
    held = frozenset(existing)
    delete = held.difference(present)
    digest = _digest(delete)
    count = len(delete)
    if count <= policy.minimum:
        reason, allowed = "within limits", True
    elif count > policy.max_share * len(held):
        reason, allowed = "share", False
    elif policy.max_count is not None and count > policy.max_count:
        reason, allowed = "count", False
    else:
        reason, allowed = "within limits", True
    if not allowed and confirmation == digest:
        reason, allowed = "confirmed", True
    if not allowed and policy.confirm_by_repeat and previous == digest:
        reason, allowed = "seen twice", True
    return DeletionDecision(allowed, reason, delete, len(held), digest)


def _digest(ids: frozenset[str]) -> str:
    """The same for the same set in any order. Lengths keep ("ab", "c") apart from ("a", "bc")."""
    state = hashlib.sha256()
    for name in sorted(ids):
        data = name.encode("utf-8", "surrogatepass")
        state.update(b"%d:" % len(data))
        state.update(data)
    return state.hexdigest()[:32]
