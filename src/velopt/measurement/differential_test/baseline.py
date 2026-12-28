"""The usual way: a few examples that came to mind."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any


def same_on_examples(
    reference: Callable[..., Any],
    candidate: Callable[..., Any],
    examples: Iterable[tuple[Any, ...]],
) -> bool:
    """Whether both functions return the same for every example."""
    return all(reference(*example) == candidate(*example) for example in examples)
