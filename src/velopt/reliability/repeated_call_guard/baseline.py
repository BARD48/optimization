"""The usual way: every call that the loop asks for is made. Only a limit of steps ends it."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from velopt.reliability.repeated_call_guard.optimized import Advice


class RunEach:
    """Has the methods of the guard, and lets everything through."""

    withdrawn: frozenset[str] = frozenset()

    def before(self, name: str, arguments: Mapping[str, Any]) -> Advice:
        return Advice(True)

    def after(
        self, name: str, arguments: Mapping[str, Any], answer: Any, *, failed: bool = False
    ) -> str | None:
        return None
