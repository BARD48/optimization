"""Make "nothing found" mean something, by hiding a case that the search has to find.

A search for leaks, slow queries or unprotected pages that finds nothing is good news, or it looked
in the wrong place, had no rights, or its pattern no longer fits. Both look the same. Here one
known case is planted before every search and removed after it. If the search misses the planted
case, its silence about everything else is worthless and the result is invalid.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Generic, TypeVar

F = TypeVar("F")
P = TypeVar("P")


@dataclass(frozen=True)
class ProbeResult(Generic[F]):
    """``findings`` are the real ones; the planted case is not among them.

    ``valid`` is ``False`` if the planted case was missed. What was found then is still real, but
    more may be there.
    """

    findings: tuple[F, ...]
    valid: bool
    reason: str = ""

    @property
    def clean(self) -> bool | None:
        """``True``: nothing is there. ``False``: something is. ``None``: nobody knows."""
        if self.findings:
            return False
        return True if self.valid else None


class ControlledProbe(Generic[F, P]):
    """A search that is tested by a planted case every time it is used.

    ``probe`` returns what it finds. ``plant`` creates a harmless case of the wanted kind, through
    the same path as real ones, and returns a token for it, which ``remove`` gets back.
    ``is_planted(finding, token)`` tells the planted case from real ones; make the token unique.

    Two runs at the same time are independent if their tokens and planted cases are. Holds no
    state between runs.
    """

    def __init__(
        self,
        probe: Callable[[], Iterable[F]],
        *,
        plant: Callable[[], P],
        remove: Callable[[P], object],
        is_planted: Callable[[F, P], bool],
    ) -> None:
        self._probe, self._plant, self._remove = probe, plant, remove
        self._is_planted = is_planted

    def run(self) -> ProbeResult[F]:
        """Plant, search, remove. The case is removed also when the search fails.

        Errors of all four functions are passed on: a search that failed has no result. An error
        of ``remove`` deserves attention, because the planted case is then still there.
        """
        token = self._plant()
        try:
            found = tuple(self._probe())
            real = tuple(item for item in found if not self._is_planted(item, token))
        finally:
            self._remove(token)
        if len(real) == len(found):
            return ProbeResult(real, False, "the planted case was not found")
        return ProbeResult(real, True)
