"""Stop a generator of structured text at the first unit that is broken.

A generator that writes units with opening and closing markers can lose its way long before it
repeats itself exactly, and then runs on to its length limit. Sound output of a format always obeys
some rules: markers match, nesting is legal, no unit covers the ground of an earlier one, no record
is far larger than all before it, and running text does not go round in circles. The text is judged
while it arrives, and at the first violation reading stops. What came before the offending unit is
kept, so that only the rest has to be asked for again.

In the default markup a unit is ``[[name attributes]]`` body ``[[/name]]``.
"""

from __future__ import annotations

import math
import re
import zlib
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

#: Where a unit lies, as all beginnings and then all ends: ``(first, last)`` for a range of lines,
#: ``(left, top, right, bottom)`` for a box.
Place = Sequence[float]
#: Gets the name and the attributes of an opening marker. ``None``: this unit has no place.
PlaceOf = Callable[[str, str], Place | None]

_NAME = re.compile(r"[\w-]+")
_DIGITS = re.compile(r"\d+")
#: Longer lines are not compared with each other; loops in them are left to the compression.
_LINE = 1000


@dataclass(frozen=True)
class Markers:
    """The grammar of the format. A marker is ``start``, a name, optional attributes and ``end``.

    A closing marker has ``slash`` before the name and nothing behind it. A marker does not contain
    a line end. A body must not contain ``start``: the format has to escape it.
    """

    start: str = "[["
    end: str = "]]"
    slash: str = "/"
    #: Which names may stand directly inside which; ``""`` is the top level. ``None``: any.
    children: Mapping[str, Collection[str]] | None = None
    #: Units whose own text is running text and is watched for loops.
    running_text: Collection[str] = ("text",)
    #: Whether anything but white space may stand outside all units.
    text_outside: bool = False

    def __post_init__(self) -> None:
        if not self.start or not self.end or not self.slash or "\n" in self.start + self.end:
            raise ValueError("start, end and slash must be given, without line ends")


@dataclass(frozen=True)
class Limits:
    """The thresholds. :func:`limits_from` derives them from outputs that are known to be sound."""

    #: A marker, delimiters included, is at most this long.
    max_marker: int = 200
    max_depth: int = 16
    #: Share of the smaller of two sibling places that may be covered by the other.
    max_overlap: float = 0.5
    #: A unit may be ``growth`` times as long as the longest earlier one of its name ...
    growth: float = 8.0
    #: ... and in any case this long. The first unit of a name has no limit.
    growth_floor: int = 4000
    #: So many lines in a row may be equal when digits are ignored.
    max_same_lines: int = 20
    #: Characters of running text that are compressed together, every quarter of that.
    window: int = 2000
    #: The window must not compress to less than this share of its size.
    min_ratio: float = 0.1

    def __post_init__(self) -> None:
        if (
            min(self.max_marker, self.max_depth, self.growth_floor, self.max_same_lines) < 1
            or self.window < 4
            or not self.growth >= 1
            or not 0 <= self.max_overlap <= 1
            or not 0 <= self.min_ratio < 1
        ):
            raise ValueError("limits out of range")


@dataclass(frozen=True)
class Broken:
    """Which rule was broken and where; all positions count characters from the start."""

    reason: str
    #: Where the offending top-level unit begins. The text before it is sound.
    unit: int
    #: Where the violation was noticed.
    position: int


class _Ground:
    """The places of sibling units, sorted by where they begin on the last axis."""

    def __init__(self) -> None:
        self._begins: list[float] = []
        self._places: list[Place] = []
        self._reach = 0.0

    def take(self, place: Place) -> float:
        """Add ``place``; return the largest share of it, or of another, that is covered twice."""
        axes = len(place) // 2
        begin, end = place[axes - 1], place[-1]
        size = math.prod(place[axes + i] - place[i] for i in range(axes))
        if size <= 0:
            return 0.0
        worst = 0.0
        first = bisect_left(self._begins, begin - self._reach)
        for other in self._places[first : bisect_left(self._begins, end)]:
            common = math.prod(
                max(0.0, min(place[axes + i], other[axes + i]) - max(place[i], other[i]))
                for i in range(axes)
            )
            if common > 0:
                smaller = min(size, math.prod(other[axes + i] - other[i] for i in range(axes)))
                worst = max(worst, common / smaller)
        at = bisect_right(self._begins, begin)
        self._begins.insert(at, begin)
        self._places.insert(at, place)
        self._reach = max(self._reach, end - begin)
        return worst


class _Unit:
    def __init__(self, name: str, start: int, deadline: float, running: bool) -> None:
        self.name = name
        self.start = start
        #: The first position that neither this unit nor any around it may reach.
        self.deadline = deadline
        self.running = running
        self.ground: dict[int, _Ground] = {}
        self.line: list[str] = []
        self.line_length = 0
        self.last_line: str | None = None
        self.same = 0
        self.tail = ""
        self.body = 0


class BrokenUnitGuard:
    """Feed it the chunks of a growing text, then call :meth:`finish`.

    The answer does not depend on where the text is cut into chunks. The work for a chunk depends
    on its length and the limits, apart from the search among sibling places (see the README). One
    guard belongs to one text and one thread.
    """

    def __init__(
        self,
        markers: Markers | None = None,
        limits: Limits | None = None,
        place: PlaceOf | None = None,
    ) -> None:
        self.markers = markers or Markers()
        self.limits = limits or Limits()
        self._place = place
        self._step = self.limits.window // 4
        self._open: list[_Unit] = []
        self._ground: dict[int, _Ground] = {}
        self._largest: dict[str, int] = {}
        self._held = ""
        #: Position of the first held character: everything before it has been judged.
        self._done = 0
        self._finished = False
        #: Characters received so far.
        self.characters = 0
        #: Top-level units that were closed.
        self.units = 0
        #: The first violation, once there is one.
        self.broken: Broken | None = None
        # What was seen; :func:`limits_from` reads it.
        self._seen_marker = self._seen_depth = self._seen_unit = self._seen_run = 0
        self._seen_growth = self._seen_overlap = 0.0
        self._seen_ratio: float | None = None

    def feed(self, chunk: str) -> Broken | None:
        """Take the next chunk and return the violation, or ``None`` while there is none."""
        if self._finished:
            raise ValueError("the guard has already finished")
        self.characters += len(chunk)
        if self.broken is not None:
            return self.broken
        text = self._held + chunk
        start, end, longest = self.markers.start, self.markers.end, self.limits.max_marker
        base, at = self._done, 0
        while self.broken is None:
            found = text.find(start, at)
            if found < 0:
                keep = next(
                    (n for n in range(len(start) - 1, 0, -1) if text.endswith(start[:n], at)), 0
                )
                self._body(base + at, text[at : len(text) - keep])
                at = len(text) - keep
                break
            self._body(base + at, text[at:found])
            at = found
            if self.broken is not None:
                break
            close = text.find(end, found + len(start), found + longest)
            stop = close if close >= 0 else found + longest
            if text.find("\n", found, stop) >= 0 or (close < 0 and len(text) - found >= longest):
                self._fail("broken marker", base + found)
            elif close < 0:
                break  # the marker is still arriving
            else:
                at = close + len(end)
                self._marker(base + found, text[found + len(start) : close], base + at)
        self._held, self._done = text[at:], base + at
        return self.broken

    def finish(self) -> Broken | None:
        """Judge the end of the text: a unit or a marker that is still open is broken now."""
        if not self._finished and self.broken is None:
            if self._held.startswith(self.markers.start):
                self._fail("broken marker", self._done)
            else:
                self._body(self._done, self._held)
                if self.broken is None and self._open:
                    self._fail("unit left open", self.characters)
        self._finished = True
        return self.broken

    def _fail(self, reason: str, position: int) -> None:
        unit = self._open[0].start if self._open else position
        self.broken = Broken(reason, unit, position)

    def _body(self, offset: int, text: str) -> None:
        """Judge text between markers that begins at ``offset``."""
        if not text:
            return
        if not self._open:
            if not self.markers.text_outside and not text.isspace():
                self._fail("text outside units", offset + len(text) - len(text.lstrip()))
            return
        unit = self._open[-1]
        found = []
        if unit.deadline < offset + len(text):
            found.append((max(int(unit.deadline), offset), "record too large"))
        if unit.running:
            line = self._lines(unit, offset, text)
            if line is not None:
                found.append((line, "same line again"))
            dense = self._compression(unit, offset, text)
            if dense is not None:
                found.append((dense, "text compresses too well"))
        if found:
            position, reason = min(found, key=lambda one: one[0])
            self._fail(reason, position)

    def _lines(self, unit: _Unit, offset: int, text: str) -> int | None:
        begin = 0
        while (end := text.find("\n", begin)) >= 0:
            self._add_to_line(unit, text[begin:end])
            if self._line_done(unit):
                return offset + end
            begin = end + 1
        self._add_to_line(unit, text[begin:])
        return None

    def _add_to_line(self, unit: _Unit, part: str) -> None:
        unit.line_length += len(part)
        if unit.line_length <= _LINE:
            unit.line.append(part)

    def _line_done(self, unit: _Unit) -> bool:
        line = "".join(unit.line).strip()
        long = unit.line_length > _LINE
        unit.line, unit.line_length = [], 0
        if not line and not long:
            return False  # blank lines do not separate the turns of a loop
        key = "" if long else _DIGITS.sub("", line).strip()
        unit.same = unit.same + 1 if key and key == unit.last_line else int(bool(key))
        unit.last_line = key
        self._seen_run = max(self._seen_run, unit.same)
        return unit.same > self.limits.max_same_lines

    def _compression(self, unit: _Unit, offset: int, text: str) -> int | None:
        window, step, at = self.limits.window, self._step, 0
        while at < len(text):
            part = text[at : at + step - unit.body % step]
            at += len(part)
            unit.body += len(part)
            unit.tail = (unit.tail + part)[-window:]
            if unit.body % step == 0 and unit.body >= window:
                raw = unit.tail.encode("utf-8", "surrogatepass")
                ratio = len(zlib.compress(raw, 1)) / len(raw)
                if self._seen_ratio is None or ratio < self._seen_ratio:
                    self._seen_ratio = ratio
                if ratio < self.limits.min_ratio:
                    return offset + at - 1
        return None

    def _marker(self, position: int, inner: str, after: int) -> None:
        self._seen_marker = max(self._seen_marker, after - position)
        open_units, slash = self._open, self.markers.slash
        if open_units and position > open_units[-1].deadline:
            self._fail("record too large", position)
        elif inner.startswith(slash):
            self._closing(position, inner[len(slash) :])
        else:
            self._opening(position, inner)

    def _closing(self, position: int, name: str) -> None:
        if not self._open or self._open[-1].name != name:
            self._fail("wrong closing marker", position)
            return
        unit = self._open[-1]
        if unit.running and self._line_done(unit):
            self._fail("same line again", position)
            return
        self._open.pop()
        size = position - unit.start
        before = self._largest.get(name)
        if before:
            self._seen_growth = max(self._seen_growth, size / before)
        self._largest[name] = max(size, before or 0)
        self._seen_unit = max(self._seen_unit, size)
        if not self._open:
            self.units += 1

    def _opening(self, position: int, inner: str) -> None:
        name, _, attributes = inner.partition(" ")
        if not _NAME.fullmatch(name):
            self._fail("broken marker", position)
            return
        parent = self._open[-1] if self._open else None
        allowed = self.markers.children
        if len(self._open) >= self.limits.max_depth or (
            allowed is not None and name not in allowed.get(parent.name if parent else "", ())
        ):
            self._fail("illegal nesting", position)
            return
        if self._place is not None:
            try:
                place = self._place(name, attributes)
            except ValueError:
                place = ()
            if place is not None:
                axes = len(place) // 2
                if (
                    not place
                    or len(place) % 2
                    or not all(map(math.isfinite, place))
                    or any(place[axes + i] < place[i] for i in range(axes))
                ):
                    self._fail("impossible place", position)
                    return
                grounds = parent.ground if parent else self._ground
                share = grounds.setdefault(axes, _Ground()).take(tuple(place))
                self._seen_overlap = max(self._seen_overlap, share)
                if share > self.limits.max_overlap:
                    self._fail("same ground again", position)
                    return
        deadline = parent.deadline if parent else math.inf
        before = self._largest.get(name)
        if before:
            limit = max(self.limits.growth_floor, self.limits.growth * before)
            deadline = min(deadline, position + math.floor(limit))
        self._open.append(_Unit(name, position, deadline, name in self.markers.running_text))
        self._seen_depth = max(self._seen_depth, len(self._open))


def limits_from(
    samples: Iterable[str],
    markers: Markers | None = None,
    *,
    place: PlaceOf | None = None,
    margin: float = 2.0,
) -> Limits:
    """Limits that the sound ``samples`` pass with room to spare: ``margin`` times what they need.

    The samples should hold the longest tables, lists and texts that are expected. ``ValueError``
    if there is none, if one breaks a rule of the markup itself, or if ``margin`` is below 1.
    """
    if not margin >= 1:
        raise ValueError("margin must be at least 1")
    free = 10**12
    lenient = Limits(
        max_marker=100_000,
        max_depth=1000,
        max_overlap=1.0,
        growth_floor=free,
        max_same_lines=free,
        min_ratio=0.0,
    )
    guards = []
    for sample in samples:
        guard = BrokenUnitGuard(markers, lenient, place)
        guard.feed(sample)
        broken = guard.finish()
        if broken is not None:
            raise ValueError(f"a sample is not sound: {broken.reason} at {broken.position}")
        guards.append(guard)
    if not guards:
        raise ValueError("at least one sample is needed")
    usual = Limits()
    ratios = [g._seen_ratio for g in guards if g._seen_ratio is not None]
    overlap = max(g._seen_overlap for g in guards)
    return Limits(
        max_marker=max(usual.max_marker, math.ceil(margin * max(g._seen_marker for g in guards))),
        max_depth=max(4, math.ceil(margin * max(g._seen_depth for g in guards))),
        max_overlap=max(usual.max_overlap, min(1.0, (1 + overlap) / 2)),
        growth=max(2.0, margin * max(g._seen_growth for g in guards)),
        growth_floor=max(1, math.ceil(margin * max(g._seen_unit for g in guards))),
        max_same_lines=max(3, math.ceil(margin * max(g._seen_run for g in guards))),
        min_ratio=min(ratios) / margin if ratios else usual.min_ratio,
    )


@dataclass(frozen=True)
class JudgedText:
    """The sound text, the violation that ended it if one did, and how much was read."""

    text: str
    broken: Broken | None
    characters_read: int


def read_until_broken(chunks: Iterable[str], guard: BrokenUnitGuard | None = None) -> JudgedText:
    """Join ``chunks`` until they end or break a rule; judge the end as well.

    After a violation no further chunk is asked for and, if ``chunks`` is a generator, it is
    closed. ``text`` is then all that came before the offending top-level unit; otherwise it is the
    whole text. An error in ``chunks`` or in the place function is raised. ``guard`` must be new.
    """
    guard = BrokenUnitGuard() if guard is None else guard
    if guard.characters:
        raise ValueError("the guard has already been used")
    parts: list[str] = []
    try:
        for chunk in chunks:
            parts.append(chunk)
            if guard.feed(chunk):
                break
    finally:
        close = getattr(chunks, "close", None)
        if close is not None:
            close()
    broken = guard.finish()
    text = "".join(parts)
    return JudgedText(text[: broken.unit] if broken else text, broken, len(text))
