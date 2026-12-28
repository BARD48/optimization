"""The usual way: every call names its class, and a call that does not gets the default."""

from __future__ import annotations

from velopt.concurrency.inherited_priority.optimized import DEFAULT_CLASS, WorkClass


def class_of_call(named: WorkClass | None = None) -> WorkClass:
    """Nothing of the caller is remembered."""
    return DEFAULT_CLASS if named is None else named
