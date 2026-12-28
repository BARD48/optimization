"""The usual way: a test that compares the rule and its copy on a few examples."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any


def agree_on_examples(
    rule: Callable[..., Any], copy: Callable[..., Any], examples: Iterable[tuple[Any, ...]]
) -> bool:
    return all(rule(*example) == copy(*example) for example in examples)
