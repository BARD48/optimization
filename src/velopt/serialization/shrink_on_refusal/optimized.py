"""Send a request that is refused as too large again, with its least valuable part cut.

The size of a request is often only estimated, because the receiver counts in units of its own. When
the estimate is wrong, the whole request is refused. Here it is cut and sent again a few times, the
cut is marked in the text, and the error of the estimate is remembered for the next request.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")

_SHORT_MARK = "[...]"


class SizeRefused(Exception):
    """Raised by ``send`` if, and only if, the receiver refused the request for its size.

    ``actual`` is the size as the receiver counted it, if it said so.
    """

    def __init__(self, message: str = "the request is too large", actual: float | None = None):
        super().__init__(message)
        self.actual = actual


@dataclass(frozen=True)
class Passage:
    """A part of a request. The one with the lowest ``value`` is cut first.

    ``value=math.inf`` protects it from being cut.
    """

    text: str
    value: float = 0.0


@dataclass(frozen=True)
class Shrunk(Generic[T]):
    """``left_out`` counts characters; if it is 0, the request was sent unchanged."""

    answer: T
    attempts: int
    left_out: int


class SizeRatio:
    """How much larger the receiver counts than the estimate; between 1 and ``highest``.

    Share one object between all requests to the same receiver. A refusal raises the factor. A
    request that had to be cut and got through at once lowers it a little, so that one unusual
    text does not shorten all others for ever. Thread-safe.
    """

    def __init__(self, *, highest: float = 4.0) -> None:
        if highest < 1:
            raise ValueError("highest must be at least 1")
        self.highest = highest
        self.factor = 1.0
        self._lock = threading.Lock()

    def raise_to(self, factor: float) -> None:
        with self._lock:
            self.factor = min(self.highest, max(self.factor, factor))

    def relax(self) -> None:
        with self._lock:
            self.factor = max(1.0, self.factor * 0.98)


def send_shrinking(
    send: Callable[[list[str]], T],
    passages: Sequence[Passage],
    *,
    limit: float,
    measure: Callable[[str], float] = len,
    ratio: SizeRatio | None = None,
    share: float = 0.75,
    attempts: int = 3,
) -> Shrunk[T]:
    """Call ``send(texts)`` with the passages' texts, cut so far that they fit.

    ``limit`` is the receiver's, ``measure(text)`` our estimate in the same unit. If the estimates
    add up to less than the limit, the texts are passed on as they are. Otherwise, and after a
    refusal, texts are cut at their end, the least valuable first; of equal ones, the last first.
    A cut text says how much of it is missing, or becomes ``[...]`` if it is hardly longer than
    that. After a refusal the next request aims at ``share`` of the refused one.

    The last :class:`SizeRefused` is raised after ``attempts`` calls, or as soon as nothing is left
    that may be cut. Every other error of ``send`` is passed on at once.
    """
    if limit <= 0 or not 0 < share < 1 or attempts < 1:
        raise ValueError("limit and attempts must be positive and share between 0 and 1")
    ratio = ratio or SizeRatio()
    sizes = [measure(passage.text) for passage in passages]
    fitted = _fit(passages, sizes, limit / ratio.factor, measure)
    attempt = 1
    while True:
        try:
            answer = send(list(fitted.texts))
        except SizeRefused as refusal:
            size = fitted.size
            if size <= 0:
                raise
            ratio.raise_to(max(limit / (size * share), (refusal.actual or 0) / size))
            shorter = _fit(passages, sizes, min(size * share, limit / ratio.factor), measure)
            if attempt >= attempts or shorter.size >= size:
                raise
            fitted, attempt = shorter, attempt + 1
        else:
            if attempt == 1 and fitted.left_out:
                ratio.relax()
            return Shrunk(answer, attempt, fitted.left_out)


@dataclass(frozen=True)
class _Fitted:
    texts: list[str]
    size: float
    left_out: int


def _fit(
    passages: Sequence[Passage],
    sizes: Sequence[float],
    budget: float,
    measure: Callable[[str], float],
) -> _Fitted:
    """The texts, cut until their sizes add up to at most ``budget`` or nothing more can be cut."""
    texts, total, left_out = [passage.text for passage in passages], sum(sizes), 0
    for index in sorted(range(len(texts)), key=lambda i: (passages[i].value, -i)):
        if total <= budget or passages[index].value == math.inf:
            break
        shorter, missing = _cut(texts[index], sizes[index] - (total - budget), measure)
        size = measure(shorter)
        if size >= sizes[index]:  # a text so short that even the mark is no gain
            shorter = _SHORT_MARK
            size = measure(shorter)
        if size < sizes[index]:
            texts[index] = shorter
            total += size - sizes[index]
            left_out += missing
    return _Fitted(texts, total, left_out)


def _mark(left_out: int) -> str:
    return f"[... {left_out} characters left out]"


def _cut(text: str, target: float, measure: Callable[[str], float]) -> tuple[str, int]:
    """The longest beginning that measures at most ``target`` with its mark, and what is missing."""
    low, high = 0, len(text) - 1
    while low < high:
        middle = (low + high + 1) // 2
        if measure(text[:middle] + _mark(len(text) - middle)) <= target:
            low = middle
        else:
            high = middle - 1
    return text[:low] + _mark(len(text) - low), len(text) - low
