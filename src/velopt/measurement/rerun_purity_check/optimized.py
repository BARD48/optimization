"""Process the same inputs twice in one process and see whether the answers stay.

Libraries keep state where nobody looks: a font or glyph table, a parser that learns, a list of
things already seen, a changed global setting. A test that processes each input once never meets
it. Here the inputs run in the given order and then again in another order, in the same process,
and the first difference names the input and the one that ran just before it.
"""

from __future__ import annotations

import copy
import random
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

Item = TypeVar("Item")
R = TypeVar("R")


@dataclass(frozen=True)
class RerunReport:
    """``reference`` holds the digest of each input's first result.

    ``differs`` is the index of the first input whose later result was another one, ``previous``
    the index of the input processed just before that run; ``first`` and ``later`` the digests.
    """

    runs: int
    reference: tuple[Hashable, ...]
    differs: int | None = None
    previous: int | None = None
    first: Hashable = None
    later: Hashable = None

    @property
    def pure(self) -> bool:
        """No difference was seen. It does not prove that there is none."""
        return self.differs is None

    def __str__(self) -> str:
        if self.pure:
            return f"no difference in {self.runs} runs"
        after = "" if self.previous is None else f" after input {self.previous}"
        return f"input {self.differs} gave another result{after}: {self.first!r} -> {self.later!r}"


def run_order(count: int, seed: int) -> list[int]:
    """The order of the second pass: a seeded shuffle that is never the first order again."""
    order = list(range(count))
    random.Random(seed).shuffle(order)
    if count > 1 and order == sorted(order):
        order = order[1:] + order[:1]
    return order


def check_rerun(
    function: Callable[[Item], R],
    inputs: Sequence[Item],
    *,
    digest: Callable[[R], Hashable] = repr,
    seed: int = 0,
) -> RerunReport:
    """Call ``function`` on all inputs in order, then again in a shuffled order.

    ``function`` must compute every time: put no result cache around it, or the second pass only
    reads it. Each call gets its own deep copy of the input. ``digest`` turns a result into the
    value that is compared; give one if ``repr`` shows addresses or leaves parts out. An exception
    counts as a result of its type, so failing only the second time is a difference.

    Stops at the first difference. ``BaseException`` that is no ``Exception`` passes through.
    Run it single-threaded: other calls in the process would be part of the state.
    """
    reference: list[Hashable] = []
    runs = 0
    previous: int | None = None

    def once(index: int) -> Any:
        nonlocal runs
        given = copy.deepcopy(inputs[index])
        runs += 1
        try:
            return digest(function(given))
        except Exception as error:
            return ("raised", type(error).__name__)

    for index in range(len(inputs)):
        reference.append(once(index))
        previous = index
    for index in run_order(len(inputs), seed):
        result = once(index)
        if result != reference[index]:
            return RerunReport(runs, tuple(reference), index, previous, reference[index], result)
        previous = index
    return RerunReport(runs, tuple(reference))
