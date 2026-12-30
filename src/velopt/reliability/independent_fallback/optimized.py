"""Fall back to a target that can actually work.

A list of fall-back targets often hides that they share things: one account's allowance, one gate,
one host. When the first target is refused because the shared thing is used up, the next in the
list is refused for the same reason, and the caller only waits longer. Here every target says what
it shares, the error says what ran out, and whatever depends on that is skipped.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class Target:
    """``uses`` names what this target shares with others, such as ``"account:a"``."""

    name: str
    uses: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Choice:
    """``targets`` in the given order; ``skipped`` maps a name to the exhausted resources."""

    targets: tuple[Target, ...]
    skipped: Mapping[str, str] = field(default_factory=dict)


class NoIndependentTarget(Exception):
    """Nothing is left that does not depend on something that is used up or has failed.

    ``errors`` holds the errors in the order they came, ``skipped`` why targets were not tried.
    """

    def __init__(
        self, errors: Sequence[Exception], used_up: Collection[str], skipped: Mapping[str, str]
    ) -> None:
        self.errors, self.used_up = tuple(errors), frozenset(used_up)
        self.skipped = dict(skipped)
        gone = ", ".join(sorted(self.used_up)) or "nothing shared"
        passed = "; ".join(f"{name} needs {why}" for name, why in self.skipped.items())
        super().__init__(
            f"no target left after {len(self.errors)} errors (used up: {gone})"
            + (f"; {passed}" if passed else "")
        )


def choose_fallbacks(
    failed: Target, candidates: Sequence[Target], used_up: Collection[str] = ()
) -> Choice:
    """The candidates worth trying after ``failed``, given the resources that are used up.

    With nothing known (``used_up`` empty) only the failed target itself is left out.
    """
    gone = frozenset(used_up)
    keep: list[Target] = []
    skipped: dict[str, str] = {}
    for candidate in candidates:
        if candidate.name == failed.name:
            continue
        shared = candidate.uses & gone
        if shared:
            skipped[candidate.name] = ", ".join(sorted(shared))
        else:
            keep.append(candidate)
    return Choice(tuple(keep), skipped)


def call_with_fallbacks(
    targets: Sequence[Target],
    send: Callable[[Target], T],
    *,
    used_up: Callable[[Exception], str | None],
    unavailable: tuple[type[Exception], ...] = (ConnectionError, TimeoutError),
    tries: int = 3,
    tries_with_alternative: int = 1,
    pause: float = 0.5,
    sleep: Callable[[float], object] = time.sleep,
) -> T:
    """``send(target)`` for the targets in order until one answers.

    ``used_up(error)`` names the resource that the error says is used up, or ``None`` when it says
    nothing of the kind. A target gets ``tries`` attempts, but only ``tries_with_alternative``
    while a later target shares nothing with it, and no second attempt when it named a resource.
    The pause between attempts on one target starts at ``pause`` seconds and doubles.

    Errors not in ``unavailable`` are raised at once. Raises :class:`NoIndependentTarget`, with
    the last error as cause, when nothing is left. Thread-safe.
    """
    if not targets:
        raise ValueError("at least one target")
    if tries < 1 or not 1 <= tries_with_alternative <= tries or pause < 0:
        raise ValueError("1 <= tries_with_alternative <= tries and pause >= 0 must hold")
    waiting = list(targets)
    gone: set[str] = set()
    errors: list[Exception] = []
    skipped: dict[str, str] = {}
    while waiting:
        target = waiting.pop(0)
        independent = any(not (other.uses & target.uses) for other in waiting)
        limit = tries_with_alternative if independent else tries
        for attempt in range(limit):
            try:
                return send(target)
            except unavailable as error:
                errors.append(error)
                resource = used_up(error)
                if resource is not None:
                    gone.add(resource)
                    break
                if attempt + 1 < limit:
                    sleep(pause * 2.0**attempt)
        choice = choose_fallbacks(target, waiting, gone)
        waiting = list(choice.targets)
        skipped.update(choice.skipped)
    raise NoIndependentTarget(errors, gone, skipped) from errors[-1]
