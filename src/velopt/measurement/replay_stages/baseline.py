"""The usual way: every variant of the last stage runs the whole pipeline again."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any


class Rerun:
    """The interface of the recorder, without recordings."""

    def __init__(self) -> None:
        self.computed = 0

    def outputs(
        self,
        stage: str,
        version: str,
        inputs: Sequence[Any],
        compute: Callable[[Any], Any],
    ) -> list[Any]:
        self.computed += len(inputs)
        return [compute(item) for item in inputs]
