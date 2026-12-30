"""The usual way: start at once, and let the requests find out what is missing."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from velopt.reliability.fail_first_guard.optimized import Check


@dataclass(frozen=True)
class LateReport:
    #: Components that turned out to be missing, in the order in which requests met them.
    problems: tuple[str, ...]
    failed_requests: int


def serve_and_see(checks: Iterable[Check], requests: Iterable[Sequence[str]]) -> LateReport:
    """Each request uses the components it names, and fails at the first one that is missing."""
    components: Mapping[str, Check] = {check.name: check for check in checks}
    found: dict[str, None] = {}
    failed = 0
    for needed in requests:
        for name in needed:
            try:
                components[name].run()
            except Exception:
                found[name] = None
                failed += 1
                break
    return LateReport(tuple(found), failed)
