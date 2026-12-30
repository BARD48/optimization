"""What a technique declares so that it can be compared: its variants, its data, its equality."""

from __future__ import annotations

import operator
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Variant:
    """One way to do the work.

    ``run`` receives the data set (or what ``setup`` returned) and returns the result that is
    compared. ``setup`` and ``teardown`` are never timed. ``unavailable`` returns the reason why
    the variant cannot run here (a missing optional package), or ``None``.
    """

    name: str
    run: Callable[[Any], Any]
    setup: Callable[[Any], Any] | None = None
    teardown: Callable[[Any], None] | None = None
    unavailable: Callable[[], str | None] | None = None


@dataclass(frozen=True)
class Suite:
    """A comparison. The first variant is the reference the others must be equivalent to."""

    technique: str
    variants: Sequence[Variant]
    datasets: Mapping[str, Callable[[], Any]]
    equivalent: Callable[[Any, Any], bool] = operator.eq
    #: Extra facts about one run, read from its result: output bytes, calls made, peak queue...
    observe: Callable[[Any], Mapping[str, float]] | None = None
    #: ``True`` when the point of the comparison is ``observe`` and not the time.
    time_is_secondary: bool = False
    notes: str = ""
    tags: Sequence[str] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        names = [variant.name for variant in self.variants]
        if len(names) < 2 or len(set(names)) != len(names):
            raise ValueError(f"{self.technique}: at least two variants with different names")
        if not self.datasets:
            raise ValueError(f"{self.technique}: at least one data set")
