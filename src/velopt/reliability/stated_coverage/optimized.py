"""A figure that carries its source and the period it really covers, or says that there is none.

A store that is switched off, or that keeps less history than the question asks for, gives a zero,
a blank or a sum over a part, and the reader takes it for the whole. Here every source says how far
back it can see and whether it is usable. The answer is a :class:`Figure`, which names its source
and its period, or :class:`Unavailable`, which has no value at all.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Generic, Literal, TypeVar

V = TypeVar("V")
R = TypeVar("R")
Reasons = tuple[tuple[str, str], ...]  #: (source, why it was not used)


@dataclass(frozen=True, slots=True)
class Period:
    """The days from ``start`` up to, and without, ``end``."""

    start: date
    end: date

    def __post_init__(self) -> None:
        if not self.start < self.end:
            raise ValueError("a period must start before it ends")

    def overlap(self, other: Period) -> Period | None:
        """The days that lie in both periods, or ``None``."""
        start, end = max(self.start, other.start), min(self.end, other.end)
        return Period(start, end) if start < end else None

    def __str__(self) -> str:
        last = self.end - timedelta(days=1)
        return f"{self.start}" if last == self.start else f"{self.start} to {last}"


@dataclass(frozen=True)
class Source(Generic[V]):
    """One place a figure can come from.

    ``read(period)`` gets the figure for a period inside what the source holds. ``since`` gives the
    first day it holds and ``until`` the day after the last complete one (``None``: no limit).
    ``unusable`` gives ``None`` or why the source cannot be asked now; the reason is shown to
    readers. ``same_definition`` says that the figure means the same as that of the first source.
    """

    name: str
    read: Callable[[Period], V]
    since: Callable[[], date]
    until: Callable[[], date] | None = None
    unusable: Callable[[], str | None] = lambda: None
    same_definition: bool = False

    def holds(self) -> Period | None:
        """What the source holds now, or ``None`` if that is nothing."""
        start = self.since()
        end = date.max if self.until is None else self.until()
        return Period(start, end) if start < end else None


@dataclass(frozen=True, slots=True)
class Figure(Generic[V]):
    """A value together with what it stands for. Keep the fields together, also in a cache."""

    value: V
    source: str
    fallback: bool  #: not from the first source
    same_definition: bool  #: means what the first source's figure means
    asked: Period
    covered: Period  #: the period the value is really about
    passed_over: Reasons = ()

    @property
    def complete(self) -> bool:
        """Whether the value is about the whole period that was asked for."""
        return self.covered == self.asked


@dataclass(frozen=True, slots=True)
class Unavailable:
    """There is no figure, and why. It has no value that could be taken for zero."""

    asked: Period
    reasons: Reasons


Measured = Figure[V] | Unavailable


def measure(
    sources: Sequence[Source[V]], asked: Period, *, short: Literal["refuse", "cut"] = "refuse"
) -> Measured[V]:
    """The figure for ``asked`` from the first source that covers it.

    ``sources`` are in the order of preference. If none covers the period, ``short="refuse"`` gives
    :class:`Unavailable`, and ``short="cut"`` takes the source that holds most of it and says which
    part. A source that raises an ``Exception``, returns ``None`` or has lost the period by the end
    of the read is named with the reason, and the next one is tried. Of an exception only the name
    of its type is kept. ``ValueError`` without sources, for equal names or an unknown ``short``.
    """
    if not sources or len({source.name for source in sources}) != len(sources):
        raise ValueError("at least one source, each with a name of its own")
    if short not in ("refuse", "cut"):
        raise ValueError("short must be 'refuse' or 'cut'")
    reasons: dict[str, str] = {}
    held: list[tuple[int, Period]] = []  # (number of the source, what of the period it holds)
    looked = 0

    def look(number: int) -> Period | None:
        source = sources[number]
        try:
            reason = source.unusable()
            if reason is not None:
                reasons[source.name] = reason
                return None
            holds = source.holds()
        except Exception as error:
            reasons[source.name] = f"could not be asked ({type(error).__name__})"
            return None
        part = asked.overlap(holds) if holds else None
        if part != asked:
            reasons[source.name] = f"holds only {part}" if part else "holds nothing of the period"
        return part

    def read(number: int, period: Period) -> Figure[V] | None:
        source = sources[number]
        try:
            value = source.read(period)
            after = source.holds()
        except Exception as error:
            reasons[source.name] = f"failed while being read ({type(error).__name__})"
            return None
        if value is None:
            reasons[source.name] = "returned nothing"
            return None
        if after is None or period.overlap(after) != period:
            reasons[source.name] = "dropped a part of the period while being read"
            return None
        reasons.pop(source.name, None)
        order = [other.name for other in sources]
        passed = tuple(sorted(reasons.items(), key=lambda item: order.index(item[0])))
        same = number == 0 or source.same_definition
        return Figure(value, source.name, number > 0, same, asked, period, passed)

    while looked < len(sources):
        part = look(looked)
        if part == asked and (found := read(looked, asked)):
            return found
        if part is not None and part != asked:
            held.append((looked, part))
        looked += 1
    if short == "cut":
        # The longest part first; equal lengths in the order of preference.
        for number, part in sorted(held, key=lambda item: item[1].start - item[1].end):
            if found := read(number, part):
                return found
    return Unavailable(
        asked, tuple((s.name, reasons[s.name]) for s in sources if s.name in reasons)
    )


def common_period(answers: Sequence[Measured[V]]) -> Period | None:
    """The days that all figures cover; ``None`` if there are none or one is unavailable."""
    common: Period | None = None
    for answer in answers:
        if not isinstance(answer, Figure):
            return None
        common = answer.covered if common is None else common.overlap(answer.covered)
        if common is None:
            return None
    return common


def combine(answers: Sequence[Measured[V]], operation: Callable[[list[V]], R]) -> Measured[R]:
    """One figure out of several; it is no better than the weakest of them.

    All must have been asked for the same period (``ValueError`` otherwise). If one is unavailable,
    so is the result. If they cover different periods, there is no result either: a sum of thirty
    days and ten days is about neither. Measure again with :func:`common_period`. The result is a
    fall-back if one part is, and has the same definition only if all parts have.
    """
    if not answers:
        raise ValueError("there is nothing to combine")
    asked = answers[0].asked
    if any(answer.asked != asked for answer in answers):
        raise ValueError("figures for different periods cannot be combined")
    figures = [answer for answer in answers if isinstance(answer, Figure)]
    if len(figures) != len(answers):
        reasons = (r for a in answers if isinstance(a, Unavailable) for r in a.reasons)
        return Unavailable(asked, tuple(dict.fromkeys(reasons)))
    covered = figures[0].covered
    if any(figure.covered != covered for figure in figures):
        parts = tuple((f.source, f"covers only {f.covered}") for f in figures if not f.complete)
        return Unavailable(asked, (("combination", "the parts cover different periods"), *parts))
    return Figure(
        operation([figure.value for figure in figures]),
        " + ".join(dict.fromkeys(figure.source for figure in figures)),
        any(figure.fallback for figure in figures),
        all(figure.same_definition for figure in figures),
        asked,
        covered,
        tuple(dict.fromkeys(r for figure in figures for r in figure.passed_over)),
    )


def render(answer: Measured[V], label: str, show: Callable[[V], str] = str) -> str:
    """One line for a reader: the label, the period that is true, the value and its doubts.

    It takes the whole answer, never a bare value, so a cut total cannot appear under the period
    that was asked for.
    """
    if isinstance(answer, Unavailable):
        why = "; ".join(f"{name}: {reason}" for name, reason in answer.reasons)
        return f"{label}, {answer.asked}: unavailable, because {why}"
    period = f"{answer.covered}"
    if not answer.complete:
        period += f" only (asked for {answer.asked})"
    note = ""
    if answer.fallback:
        note = f" [from {answer.source}"
        note += "]" if answer.same_definition else ", which counts differently]"
    return f"{label}, {period}: {show(answer.value)}{note}"


def _dates(period: Period) -> list[str]:
    return [period.start.isoformat(), period.end.isoformat()]


def _period(dates: Sequence[str]) -> Period:
    return Period(date.fromisoformat(dates[0]), date.fromisoformat(dates[1]))


def to_record(answer: Measured[V]) -> dict[str, Any]:
    """The whole answer as plain values, for a cache or a queue. The value is taken as it is."""
    if isinstance(answer, Unavailable):
        return {"asked": _dates(answer.asked), "reasons": [list(r) for r in answer.reasons]}
    return {
        "value": answer.value,
        "source": answer.source,
        "fallback": answer.fallback,
        "same_definition": answer.same_definition,
        "asked": _dates(answer.asked),
        "covered": _dates(answer.covered),
        "passed_over": [list(r) for r in answer.passed_over],
    }


def from_record(record: dict[str, Any]) -> Measured[Any]:
    """The answer again. ``KeyError`` if a field is missing: there are no defaults to guess."""
    asked = _period(record["asked"])
    if "reasons" in record:
        return Unavailable(asked, tuple((name, why) for name, why in record["reasons"]))
    return Figure(
        record["value"],
        record["source"],
        record["fallback"],
        record["same_definition"],
        asked,
        _period(record["covered"]),
        tuple((name, why) for name, why in record["passed_over"]),
    )
