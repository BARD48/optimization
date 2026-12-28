"""Prove that an arm of a comparison really ran with its own setting.

A setting is written and believed. It may be capped by the server, overwritten by a config reload,
read only at the next start, or left over from the other arm, and two equal arms are then reported
as "no difference". Here the value in effect is read back at the start, during the arm and at its
end, and one wrong or failed reading makes the arm void.
"""

from __future__ import annotations

import operator
from collections.abc import Callable
from types import TracebackType
from typing import Generic, TypeVar

T = TypeVar("T")


class verified_arm(Generic[T]):
    """``with verified_arm(expected, read) as arm: ...``, then look at ``arm.valid``.

    ``read`` returns the value in effect, asked from whoever applies it and not from the place
    where it was written. ``apply(expected)`` is called first if given. Call :meth:`check` from
    the workload, best after each batch of work: with fewer than ``min_checks`` such checks the
    arm is void, because nobody looked while it mattered. ``same`` compares two values.

    Nothing is raised for a void arm, and an exception of the block passes through. After the
    block ``valid`` is the verdict; ``problems`` explains it. Not thread-safe.
    """

    def __init__(
        self,
        expected: T,
        read: Callable[[], T],
        *,
        apply: Callable[[T], object] | None = None,
        min_checks: int = 1,
        same: Callable[[T, T], bool] = operator.eq,
    ) -> None:
        if min_checks < 0:
            raise ValueError("min_checks must not be negative")
        self.expected = expected
        self.problems: list[str] = []
        self.checks = 0
        self._read, self._apply, self._same = read, apply, same
        self._min_checks = min_checks
        self._ended = False

    @property
    def valid(self) -> bool | None:
        """``False`` once anything was wrong, ``True`` after an end without problems."""
        if self.problems:
            return False
        return True if self._ended else None

    def check(self) -> bool:
        """Read the value now. ``False`` if it is not the expected one: stopping saves time."""
        self.checks += 1
        return self._look(f"check {self.checks}")

    def _look(self, moment: str) -> bool:
        try:
            found = self._read()
            fits = bool(self._same(self.expected, found))
        except Exception as error:
            self._note(f"{moment}: could not be read ({type(error).__name__}: {error})")
            return False
        if not fits:
            self._note(f"{moment}: {found!r} in effect instead of {self.expected!r}")
        return fits

    def _note(self, problem: str) -> None:
        if len(self.problems) < 20:  # a long arm with a wrong value repeats itself
            self.problems.append(problem)

    def __enter__(self) -> verified_arm[T]:
        self.problems, self.checks, self._ended = [], 0, False
        if self._apply is not None:
            self._apply(self.expected)
        self._look("start")
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._look("end")
        if self.checks < self._min_checks:
            self._note(f"checked {self.checks} times during the arm, {self._min_checks} wanted")
        if kind is not None:
            self._note(f"the block ended with {kind.__name__}")
        self._ended = True
