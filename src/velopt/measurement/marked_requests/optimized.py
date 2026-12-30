"""Every request of a load carries a mark of its own, and the report follows each mark.

After a drill with a crash, a failover or retries the totals can look right although one request
ran twice and another never. With a unique mark in every payload, the stand-in for the downstream
service logs which marks reached it and the stored records are searched for the same marks. The
result is a count for each request, set beside what its client was told.
"""

from __future__ import annotations

import re
import secrets
import threading
from collections.abc import Callable, Hashable, Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

Told = Literal["accepted", "refused", "unknown"]
Verdict = Literal["lost", "doubled", "done although refused", "unknown and done", "unexpected call"]

ROWS = "rows"
_MARK = re.compile(r"mk-[0-9a-f]{24}")


def new_mark() -> str:
    """A mark that no other request has: ``mk-`` and 24 random hexadecimal digits."""
    return f"mk-{secrets.token_hex(12)}"


def find_marks(data: object) -> set[str]:
    """The marks anywhere in ``data``: text, bytes, mappings, sequences and sets are searched
    through; of other objects the ``str`` is read. A mark that was encoded, cut or changed in
    case is not found.
    """
    if isinstance(data, str):
        return set(_MARK.findall(data))
    if isinstance(data, bytes | bytearray):
        return set(_MARK.findall(bytes(data).decode("latin-1")))
    if isinstance(data, Mapping):
        data = [*data.keys(), *data.values()]
    if isinstance(data, list | tuple | set | frozenset):
        return set().union(*(find_marks(item) for item in data))
    return set(_MARK.findall(str(data)))


def mark_changes_key(key_of: Callable[[str], Hashable]) -> bool:
    """Whether the chosen place for the mark changes a cache or deduplication key.

    ``key_of(mark)`` builds one and the same request with ``mark`` in that place and returns the
    key that the system under test would compute. If this is ``True``, a marked load never hits
    that cache, and the drill tests another path than real traffic takes.
    """
    return key_of(new_mark()) != key_of(new_mark())


@dataclass(frozen=True)
class MarkedRequest:
    """A request whose effect is not what its client was told. ``counts``: calls of each kind
    that carried its mark, and ``rows``.
    """

    mark: str
    told: Told
    counts: Mapping[str, int]
    verdicts: tuple[Verdict, ...]


@dataclass(frozen=True)
class MarkReport:
    """``distribution[kind][n]`` is the number of requests that reached ``kind`` exactly n times.

    ``strangers``: marks that were seen but never sent. ``unmarked``: calls and records without
    any mark, which happens when the mark does not travel that far. ``unanswered``: requests for
    which nobody said what the client was told; they count as ``unknown``.
    """

    sent: int
    told: Mapping[Told, int]
    distribution: Mapping[str, Mapping[int, int]]
    deviations: tuple[MarkedRequest, ...]
    strangers: Mapping[str, tuple[str, ...]]
    unmarked: Mapping[str, int]
    unanswered: int

    def marks(self, verdict: Verdict) -> tuple[str, ...]:
        """The marks with this verdict."""
        return tuple(item.mark for item in self.deviations if verdict in item.verdicts)

    @property
    def clean(self) -> bool:
        """Nothing lost, doubled, done against the answer or left open, and no stranger.
        ``unmarked`` is not judged: read it.
        """
        return not self.deviations and not self.strangers


class MarkedRun:
    """The marks of one drill and everything seen of them. Safe for threads and tasks.

    ``mark()`` before a request is sent, the same mark for all its retries; ``told`` once, with
    the final answer; ``downstream`` from the stand-in for each call; ``stored`` for each record
    found afterwards. Memory grows with the number of requests.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sent: dict[str, Told | None] = {}
        self._seen: dict[str, dict[str, int]] = {}
        self._unmarked: dict[str, int] = {}

    def mark(self) -> str:
        mark = new_mark()
        with self._lock:
            self._sent[mark] = None
        return mark

    def told(self, mark: str, answer: Told) -> None:
        if answer not in ("accepted", "refused", "unknown"):
            raise ValueError(f"the answer is accepted, refused or unknown, not {answer!r}")
        with self._lock:
            if mark not in self._sent:
                raise ValueError(f"{mark} was not sent by this run")
            if self._sent[mark] not in (None, answer):
                raise ValueError(f"{mark} was already told {self._sent[mark]}")
            self._sent[mark] = answer

    def downstream(self, payload: object, kind: str = "call") -> None:
        """One call that reached the downstream service. A batch counts for each of its marks."""
        if kind == ROWS:
            raise ValueError(f"{ROWS!r} is the name of the stored records")
        self._note(kind, find_marks(payload))

    def stored(self, records: Iterable[object]) -> None:
        """Search stored records, each one on its own. Call it once, after the drill has ended."""
        for record in records:
            self._note(ROWS, find_marks(record))

    def report(self, *, calls: Mapping[str, int] | None = None, rows: int | None = 1) -> MarkReport:
        """``calls``: how often a done request reaches each kind of call, for example
        ``{"model": 1}``. ``rows``: how many records it leaves; ``None`` to leave rows out.

        A kind that is not in ``calls`` but carries marks is an ``unexpected call``.
        """
        expected = dict(calls or {})
        if rows is not None:
            expected[ROWS] = rows
        if not any(number > 0 for number in expected.values()):
            raise ValueError("say what a done request does, or nothing can be found lost")
        with self._lock:
            sent = dict(self._sent)
            seen = {kind: dict(marks) for kind, marks in self._seen.items()}
            unmarked = dict(self._unmarked)
        if rows is None:
            seen.pop(ROWS, None)
        kinds = list(dict.fromkeys([*expected, *seen]))
        distribution: dict[str, dict[int, int]] = {kind: {} for kind in kinds}
        told: dict[Told, int] = {"accepted": 0, "refused": 0, "unknown": 0}
        deviations = []
        for mark, answer in sent.items():
            heard: Told = answer or "unknown"
            told[heard] += 1
            counts = {kind: seen.get(kind, {}).get(mark, 0) for kind in kinds}
            for kind, count in counts.items():
                distribution[kind][count] = distribution[kind].get(count, 0) + 1
            verdicts = _judge(heard, counts, expected)
            if verdicts:
                deviations.append(MarkedRequest(mark, heard, counts, verdicts))
        strangers = {
            kind: tuple(sorted(mark for mark in marks if mark not in sent))
            for kind, marks in seen.items()
        }
        return MarkReport(
            len(sent),
            told,
            {kind: dict(sorted(found.items())) for kind, found in distribution.items()},
            tuple(deviations),
            {kind: marks for kind, marks in strangers.items() if marks},
            unmarked,
            sum(answer is None for answer in sent.values()),
        )

    def _note(self, kind: str, marks: set[str]) -> None:
        with self._lock:
            found = self._seen.setdefault(kind, {})
            if not marks:
                self._unmarked[kind] = self._unmarked.get(kind, 0) + 1
            for mark in marks:
                found[mark] = found.get(mark, 0) + 1


def _judge(
    told: Told, counts: Mapping[str, int], expected: Mapping[str, int]
) -> tuple[Verdict, ...]:
    verdicts: list[Verdict] = []
    done = any(counts.values())
    if told == "accepted" and any(counts[kind] < number for kind, number in expected.items()):
        verdicts.append("lost")
    if any(counts[kind] > number for kind, number in expected.items()):
        verdicts.append("doubled")
    if told == "refused" and done:
        verdicts.append("done although refused")
    if told == "unknown" and done:
        verdicts.append("unknown and done")
    if any(count and kind not in expected for kind, count in counts.items()):
        verdicts.append("unexpected call")
    return tuple(verdicts)
