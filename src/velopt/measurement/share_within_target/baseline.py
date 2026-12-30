"""The usual way: failed requests go to another counter, and the rest is summed up."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class SuccessShare:
    target: float
    within: int
    total: int  #: successful requests only
    failed: int

    @property
    def share(self) -> float:
        return self.within / self.total


def share_of_successes(seconds: Iterable[float | None], target: float) -> SuccessShare | None:
    """The share of the successful requests that took at most ``target`` seconds."""
    values = list(seconds)
    finished = [value for value in values if value is not None]
    if not finished:
        return None
    within = sum(value <= target for value in finished)
    return SuccessShare(target, within, len(finished), len(values) - len(finished))


def percentile_of_successes(seconds: Sequence[float | None], share: float) -> float | None:
    """The duration that ``share`` of the successful requests did not exceed."""
    finished = sorted(value for value in seconds if value is not None)
    if not finished:
        return None
    return finished[min(len(finished) - 1, int(share * len(finished)))]
