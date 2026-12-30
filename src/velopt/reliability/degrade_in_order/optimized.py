"""Shrinks a request that is too large for its consumer, the least painful cut first.

By the time a request turns out to be over-full, everything in it has been found and paid for.
Failing throws that away, and cutting on a guess removes what the answer needs. Here the cuts come
in a fixed order and stop as soon as the request fits. What is cut leaves a note with its name, so
the consumer can ask for it.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class RequestPart:
    """A piece of the request. ``name`` is the reference under which it can be asked for again.

    An ``essential`` part is never changed. A ``gathering`` part only helps to find more, like the
    description of a source, and is of no use once the gathering has ended.
    """

    name: str
    text: str
    essential: bool = False
    gathering: bool = False


Fits = Callable[[Sequence[RequestPart]], bool]


@dataclass(frozen=True)
class DegradeStep:
    """``apply(parts, fits)`` returns the smaller parts, and may stop early when they fit."""

    name: str
    apply: Callable[[list[RequestPart], Fits], list[RequestPart]]


class NothingLeft(RuntimeError):
    """The consumer refuses the request although every step was taken."""

    def __init__(self, applied: Sequence[str], size: int) -> None:
        steps = ", ".join(applied) or "none that helped"
        super().__init__(f"still too large with {size} characters; steps taken: {steps}")
        self.applied, self.size = tuple(applied), size


def _size(parts: Iterable[RequestPart]) -> int:
    return sum(len(part.text) for part in parts)


def page_largest(size: int) -> DegradeStep:
    """Keep the first ``size`` characters of the largest part, and say how to get the rest."""
    if size < 1:
        raise ValueError("size must be at least 1")

    def apply(parts: list[RequestPart], fits: Fits) -> list[RequestPart]:
        cuttable = [part for part in parts if not (part.essential or part.gathering)]
        if not cuttable:
            return parts
        largest = max(cuttable, key=lambda part: len(part.text))
        note = f"\n[{largest.name}: first {size} of {len(largest.text)} characters]"
        return _shorten(parts, largest, largest.text[:size] + note)

    return DegradeStep("page the largest", apply)


def stop_gathering() -> DegradeStep:
    """Leave out what serves only to find more. The consumer then works with what is there."""
    return DegradeStep(
        "stop gathering",
        lambda parts, fits: [part for part in parts if part.essential or not part.gathering],
    )


def notes_for_oldest(keep: int = 1) -> DegradeStep:
    """Replace parts by a note with their name, from the first on, but not the last ``keep``."""
    if keep < 0:
        raise ValueError("keep must not be negative")

    def apply(parts: list[RequestPart], fits: Fits) -> list[RequestPart]:
        cuttable = [part for part in parts if not (part.essential or part.gathering)]
        for part in cuttable[: len(cuttable) - keep if keep else None]:
            if fits(parts):
                break
            parts = _shorten(parts, part, f"[{part.name}: left out, ask for it by name]")
        return parts

    return DegradeStep("notes for the oldest", apply)


def _shorten(parts: list[RequestPart], chosen: RequestPart, text: str) -> list[RequestPart]:
    if len(text) >= len(chosen.text):
        return parts
    return [replace(part, text=text) if part is chosen else part for part in parts]


class Ladder:
    """The steps for one kind of request, and what is known about its consumer.

    The consumer counts in ``units`` of its own (tokens, bytes, rows), of which it takes
    ``capacity``. How many units a character makes is learned from what it reports; until then, and
    without a capacity, only its refusals start a step. The highest of the last ratios counts, less
    a ``margin``. Use one object for each consumer; sharing it between threads can only lose a
    report.
    """

    def __init__(
        self, steps: Sequence[DegradeStep], *, capacity: float | None = None, margin: float = 0.05
    ) -> None:
        if len({step.name for step in steps}) != len(steps):
            raise ValueError("every step needs a name of its own")
        if (capacity is not None and not capacity > 0) or not 0 <= margin < 1:
            raise ValueError("capacity must be above 0 and margin from 0 to below 1")
        self.steps = tuple(steps)
        self.capacity = capacity
        self._margin = margin
        self._ratios: deque[float] = deque(maxlen=20)

    def learn(self, characters: int, units: float) -> None:
        """Tell how many units the consumer counted for a request of so many characters."""
        if characters > 0 and units > 0:
            self._ratios.append(units / characters)

    def start(self, parts: Iterable[RequestPart]) -> Descent:
        """Begin with a request. If the estimate says that it is too large, steps are taken now."""
        return Descent(self, list(parts))

    def _fits(self, characters: int, ratio: float | None) -> bool | None:
        """``None``: cannot tell."""
        ratio = ratio or max(self._ratios, default=None)
        if ratio is None or self.capacity is None:
            return None
        return characters * ratio <= self.capacity * (1 - self._margin)


class Descent:
    """One request on its way down. Send :attr:`parts`; on a refusal call :meth:`refused`."""

    def __init__(self, ladder: Ladder, parts: list[RequestPart]) -> None:
        self._ladder = ladder
        self._parts = parts
        self._left = list(ladder.steps)
        self._applied: list[str] = []
        while self._left and ladder._fits(self.size, None) is False:
            self._next(lambda parts: bool(ladder._fits(_size(parts), None)))

    @property
    def parts(self) -> tuple[RequestPart, ...]:
        return tuple(self._parts)

    @property
    def size(self) -> int:
        """Characters of all parts."""
        return _size(self._parts)

    @property
    def applied(self) -> tuple[str, ...]:
        """The steps that made the request smaller, in order."""
        return tuple(self._applied)

    def refused(self, *, units: float | None = None, capacity: float | None = None) -> None:
        """The consumer said "too large". Take the next step, or as many as its numbers call for.

        Pass on the numbers of the refusal if it has any: the ``units`` it counted and its
        ``capacity``. With both the steps go just as far as needed; without them, one whole step is
        taken. Raises :class:`NothingLeft` if no step is left that makes the request smaller.
        """
        if capacity is not None:
            self._ladder.capacity = capacity
        ratio = None
        if units is not None and self.size:
            ratio = units / self.size
            self._ladder.learn(self.size, units)

        def fits(parts: Sequence[RequestPart]) -> bool:
            # An estimate from other requests was wrong here, or there would be no refusal.
            return ratio is not None and bool(self._ladder._fits(_size(parts), ratio))

        changed = False
        while self._left and not (changed and (ratio is None or fits(self._parts))):
            changed |= self._next(fits)
        if not changed:
            raise NothingLeft(self._applied, self.size)

    def _next(self, fits: Fits) -> bool:
        step = self._left.pop(0)
        before = self._parts
        after = step.apply(list(before), fits)
        kept = {id(part) for part in after}
        if any(part.essential and id(part) not in kept for part in before):
            raise ValueError(f"step {step.name!r} changed an essential part")
        if _size(after) >= _size(before):
            return False
        self._parts = after
        self._applied.append(step.name)
        return True
