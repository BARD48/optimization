"""Finds the shapes that make a backtracking regular expression run for ever.

``re`` tries every way in which a pattern can match before it gives up. For ``(a+)+$`` the number of
ways doubles with every further ``a``. The number of ways is a property of the pattern: it can be
read from its parsed form without any input.

The pattern becomes a graph in which every character position is a node and an edge says what may
follow. Two different walks over the same text that leave a node and meet again in it can be
repeated at will: that is exponential. A walk that may leave one repeat for the next one at many
places of the same text is polynomial. Both are refused. Doubtful cases are refused as well.
"""

from __future__ import annotations

import importlib
import re
from collections.abc import Iterable
from typing import Any, AnyStr, Generic, NamedTuple

MAX_PATTERN = 1000
MAX_INPUT = 10_000

_MOST_NODES = 500
_MOST_STEPS = 500_000
#: Choices between overlapping parts multiply, also without any repeat, as in ``a?a?a?a?aaaa``.
_MOST_WAYS = 1024


class UnsafePattern(ValueError):
    """The pattern may need far more time than its input is long, or cannot be judged."""


class InputTooLong(ValueError):
    """The text is longer than the guarded pattern accepts."""


def check_pattern(pattern: str | bytes, flags: int = 0, *, max_length: int = MAX_PATTERN) -> None:
    """Return if the pattern is safe to run, raise :class:`UnsafePattern` if it may not be.

    Conservative by contract: every pattern with nested or overlapping repeats that could backtrack
    exponentially or polynomially is refused, and some harmless ones are too. Back references,
    conditional groups and constructs this version of the parser does not know are always refused.
    An invalid pattern raises ``re.error``, as ``re.compile`` does.
    """
    if len(pattern) > max_length:
        raise UnsafePattern(f"longer than {max_length} characters")
    parse = getattr(_parser(), "parse", None)
    if parse is None:
        raise UnsafePattern("this Python offers no way to inspect a pattern")
    try:
        tree = parse(pattern, int(flags) & ~int(re.DEBUG))
        parts = [(tree, tree.state.flags)]  # look-arounds are added while the graph is built
        for part, scope in parts:
            graph = _Graph(parts)
            graph.judge(graph.sequence(part, scope))
    except (AttributeError, TypeError, KeyError, IndexError) as error:
        raise UnsafePattern("this pattern cannot be inspected") from error
    except RecursionError:
        raise UnsafePattern("nested too deeply") from None


class GuardedPattern(Generic[AnyStr]):
    """A checked pattern with a bound on its input. Made by :func:`compile_guarded`."""

    def __init__(self, compiled: re.Pattern[AnyStr], max_input: int) -> None:
        self._compiled: re.Pattern[AnyStr] = compiled
        self._max_input = max_input

    def search(self, text: AnyStr) -> re.Match[AnyStr] | None:
        return self._compiled.search(self._bounded(text))

    def match(self, text: AnyStr) -> re.Match[AnyStr] | None:
        return self._compiled.match(self._bounded(text))

    def fullmatch(self, text: AnyStr) -> re.Match[AnyStr] | None:
        return self._compiled.fullmatch(self._bounded(text))

    def _bounded(self, text: AnyStr) -> AnyStr:
        if len(text) > self._max_input:
            raise InputTooLong(f"{len(text)} characters, at most {self._max_input} are accepted")
        return text


def compile_guarded(
    pattern: AnyStr, flags: int = 0, *, max_input: int = MAX_INPUT
) -> GuardedPattern[AnyStr]:
    """Check a pattern and compile it. Its methods raise :class:`InputTooLong` for long texts.

    The bound still matters for a safe pattern: ``search`` starts again at every position, so a
    text of n characters can cost n times n steps.
    """
    if max_input < 1:
        raise ValueError("max_input must be at least 1")
    check_pattern(pattern, flags)
    return GuardedPattern(re.compile(pattern, flags), max_input)


def _parser() -> Any:
    """The parser of ``re``. It is not a public module, so its absence is an expected case."""
    try:
        return importlib.import_module("re._parser")
    except ImportError:
        return None


# --- Sets of characters -------------------------------------------------------------------------
# One integer: a bit for each ASCII character, and one bit for each of a few classes of all others.
# A set that holds some characters of a class gets its bit, so sets may seem to overlap, never the
# other way round.

# The last three classes are what ``re.IGNORECASE`` takes for i, s and k, such as the Kelvin sign.
_DIGIT, _LETTER, _SPACE, _OTHER, _I, _S, _K = (1 << 128 << number for number in range(7))
_ALL = (1 << 135) - 1
_BEYOND = _ALL & ~((1 << 128) - 1)
_LIKE_ASCII = {0x130: _I, 0x131: _I, 0x17F: _S, 0x212A: _K}


def _ascii(characters: Iterable[str]) -> int:
    return sum(1 << ord(character) for character in set(characters))


_CHARS = [chr(code) for code in range(128)]
_UPPER, _LOWER = _ascii(c for c in _CHARS if c.isupper()), _ascii(c for c in _CHARS if c.islower())
#: name -> (ASCII characters, what Unicode adds to them)
_CATEGORIES = {
    "DIGIT": (_ascii("0123456789"), _DIGIT),
    "SPACE": (_ascii(" \t\n\r\f\v"), _SPACE | _ascii("\x1c\x1d\x1e\x1f")),
    "WORD": (_ascii(c for c in _CHARS if c.isalnum() or c == "_"), _BEYOND & ~(_SPACE | _OTHER)),
}
#: Characters that are the same when the case is ignored, besides the ASCII letters. The last
#: group is wider than need be: letters and symbols of other scripts are not told apart.
_SAME = (_ascii("iI") | _I, _ascii("sS") | _S, _ascii("kK") | _K, _LETTER | _OTHER)


def _one(code: int) -> int:
    if code < 128:
        return 1 << code
    character = chr(code)
    if code in _LIKE_ASCII:
        return _LIKE_ASCII[code]
    if character.isdecimal():
        return _DIGIT
    if character.isalnum():
        return _LETTER
    return _SPACE if character.isspace() else _OTHER


def _member(name: str, value: Any, flags: int) -> tuple[int, int]:
    """What one member of a set may match, and what it matches for certain."""
    if name == "LITERAL":
        return _one(value), _one(value) if value < 128 else 0
    if name == "RANGE":
        low, high = value
        within = ((1 << min(high, 127) + 1) - 1) & ~((1 << min(low, 128)) - 1)
        return within | (_BEYOND if high > 127 else 0), within
    category = value.name.removeprefix("CATEGORY_")
    found, added = _CATEGORIES[category.removeprefix("NOT_")]
    if flags & re.UNICODE:
        found |= added
    if category.startswith("NOT_"):
        found = _ALL & ~found
    return found, found


def _characters(name: str, value: Any, flags: int) -> int:
    """Everything that a single character position may match."""
    if flags & re.LOCALE:  # what a byte means is not known here
        return _ALL
    if name == "ANY":
        return _ALL if flags & re.DOTALL else _ALL & ~_one(10)
    members = [(op.name, item) for op, item in value] if name == "IN" else [("LITERAL", value)]
    negated = name == "NOT_LITERAL" or members[0][0] == "NEGATE"
    may = must = 0
    for kind, item in members:
        if kind != "NEGATE":
            more, surely = _member(kind, item, flags)
            may, must = may | more, must | surely
    found = _ALL & ~must if negated else may
    if flags & re.IGNORECASE:
        found |= (found & _UPPER) << 32 | (found & _LOWER) >> 32
        for group in _SAME:
            found |= group if found & group else 0
    return found


# --- The graph ----------------------------------------------------------------------------------


class _Piece(NamedTuple):
    """A part of the pattern: in how many ways it matches nothing, and the nodes at both ends.

    Numbers of ways are counted up to a limit, which stands for "too many".
    """

    empty: int
    first: dict[int, int]
    last: dict[int, int]


_NOTHING = _Piece(1, {}, {})
_LIMIT = _MOST_WAYS + 1


def _add(ways: dict[int, int], more: dict[int, int], times: int = 1) -> dict[int, int]:
    if not times:
        return ways
    total = dict(ways)
    for node, count in more.items():
        total[node] = min(_LIMIT, total.get(node, 0) + count * times)
    return total


class _Graph:
    def __init__(self, parts: list[tuple[Any, int]]) -> None:
        self._parts = parts
        self._sets = [0]  # node 0 is the start
        self._next: list[dict[int, int]] = [{}]
        self._steps = 0

    def _step(self, count: int = 1) -> None:
        self._steps += count
        if self._steps > _MOST_STEPS or len(self._sets) > _MOST_NODES:
            raise UnsafePattern("too complex to be judged")

    # Building it

    def _connect(self, last: dict[int, int], first: dict[int, int]) -> None:
        self._step(len(last) * len(first))
        for node, count in last.items():
            self._next[node] = _add(self._next[node], first, count)

    def _join(self, left: _Piece, right: _Piece) -> _Piece:
        self._connect(left.last, right.first)
        return _Piece(
            min(_LIMIT, left.empty * right.empty),
            _add(left.first, right.first, left.empty),
            _add(right.last, left.last, right.empty),
        )

    def sequence(self, items: Any, flags: int) -> _Piece:
        piece = _NOTHING
        for op, value in items:
            piece = self._join(piece, self._item(op.name, value, flags))
        return piece

    def _item(self, name: str, value: Any, flags: int) -> _Piece:
        self._step()
        if name in ("LITERAL", "NOT_LITERAL", "ANY", "IN"):
            self._sets.append(_characters(name, value, flags))
            self._next.append({})
            node = {len(self._sets) - 1: 1}
            return _Piece(0, node, node)
        if name == "SUBPATTERN":
            _, added, removed, items = value
            if added & (re.ASCII | re.LOCALE | re.UNICODE):
                flags &= ~int(re.ASCII | re.LOCALE | re.UNICODE)
            return self.sequence(items, (flags | added) & ~removed)
        if name == "BRANCH":
            pieces = [self.sequence(items, flags) for items in value[1]]
            whole = _Piece(0, {}, {})
            for piece in pieces:
                whole = _Piece(
                    min(_LIMIT, whole.empty + piece.empty),
                    _add(whole.first, piece.first),
                    _add(whole.last, piece.last),
                )
            return whole
        if name in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            return self._repeat(int(value[0]), int(value[1]), value[2], flags)
        if name == "ATOMIC_GROUP":  # taken for an ordinary group, which can only be worse
            return self.sequence(value, flags)
        if name in ("ASSERT", "ASSERT_NOT"):
            self._parts.append((value[1], flags))
            return _NOTHING
        if name in ("AT", "FAILURE"):
            return _NOTHING
        raise UnsafePattern(f"{name.lower()} is not allowed")

    def _repeat(self, least: int, most: int, items: Any, flags: int) -> _Piece:
        if most == 0:
            return _NOTHING
        shortest, longest = items.getwidth()
        if least == most and shortest == longest and least * max(1, shortest) <= 256:
            piece = _NOTHING
            for _ in range(least):  # a fixed length leaves no choice: write it out
                piece = self._join(piece, self.sequence(items, flags))
            return piece
        body = self.sequence(items, flags)
        if most == 1:
            return body._replace(empty=min(_LIMIT, body.empty + 1))
        if body.empty and least > 1:
            raise UnsafePattern("something that can be empty is repeated a number of times")
        self._connect(body.last, body.first)
        # A last round that matches nothing is another way to do the same.
        last = _add({}, body.last, 1 + body.empty)
        return _Piece(min(_LIMIT, body.empty + (least == 0)), body.first, last)

    # Judging it

    def judge(self, whole: _Piece) -> None:
        self._next[0] = whole.first
        nodes = range(len(self._sets))
        reach = [sum(1 << node for node in following) for following in self._next]
        for middle in nodes:
            for node in nodes:
                if reach[node] >> middle & 1:
                    reach[node] |= reach[middle]
        # Nodes that can be left and met again, each with all others of the same repeat.
        loops = {
            node: frozenset(n for n in nodes if reach[node] >> n & 1 and reach[n] >> node & 1)
            for node in nodes
            if reach[node] >> node & 1
        }
        for loop in set(loops.values()):
            if self._meets_again(loop):
                raise UnsafePattern("a repeat can match the same text in many ways")
        for left, loop in loops.items():
            for right, other in loops.items():
                after = right not in loop and reach[left] >> right & 1
                if after and self._can_share(left, loop, right, other):
                    raise UnsafePattern("two repeats after each other can share the same text")
        ways = 1
        for node in nodes:
            ways *= self._ways(node)
            if ways > _MOST_WAYS:
                raise UnsafePattern("too many choices that overlap")

    def _ways(self, node: int) -> int:
        """In how many ways one character can lead on from this node, at most."""
        counts: dict[int, int] = {}  # set of characters -> ways to it
        once = twice = 0
        for following, count in self._next[node].items():
            characters = self._sets[following]
            twice |= characters if count > 1 else once & characters
            once |= characters
            counts[characters] = counts.get(characters, 0) + count
        most = 1
        while twice:  # only characters that more than one way accepts
            character = twice & -twice
            twice ^= character
            self._step(len(counts))
            most = max(most, sum(n for characters, n in counts.items() if characters & character))
        return most

    def _meets_again(self, loop: frozenset[int]) -> bool:
        """Whether two different walks over one text can begin and end in the same node."""
        inside = {node: [n for n in self._next[node] if n in loop] for node in loop}
        if any(self._next[node][n] > 1 for node in loop for n in inside[node]):
            return True
        waiting = [(node, node) for node in loop]
        seen, before = set(waiting), {}  # type: ignore[var-annotated]
        while waiting:
            pair = waiting.pop()
            for a in inside[pair[0]]:
                self._step()
                for b in inside[pair[1]]:
                    self._step()
                    if self._sets[a] & self._sets[b]:
                        before.setdefault((a, b), []).append(pair)
                        if (a, b) not in seen:
                            seen.add((a, b))
                            waiting.append((a, b))
        # Backwards from the meetings: does any of these walks come from two different nodes?
        waiting = [(node, node) for node in loop]
        met = set(waiting)
        while waiting:
            for pair in before.get(waiting.pop(), ()):
                if pair[0] != pair[1]:
                    return True
                if pair not in met:
                    met.add(pair)
                    waiting.append(pair)
        return False

    def _can_share(
        self, left: int, loop: frozenset[int], right: int, other: frozenset[int]
    ) -> bool:
        """Whether one text leads from left to left, from left to right, and from right to right."""
        begin, end = (left, left, right), (left, right, right)
        waiting, seen = [begin], {begin}
        while waiting:
            one, two, three = waiting.pop()
            for a in self._next[one]:
                if a not in loop:
                    continue
                for c in self._next[three]:
                    self._step()
                    both = self._sets[a] & self._sets[c]
                    if c not in other or not both:
                        continue
                    for b in self._next[two]:
                        self._step()
                        state = (a, b, c)
                        if both & self._sets[b] and state not in seen:
                            if state == end:
                                return True
                            seen.add(state)
                            waiting.append(state)
        return False
