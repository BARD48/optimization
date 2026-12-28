"""The usual way: ready as soon as the process is up."""

from __future__ import annotations

from collections.abc import Callable

from velopt.reliability.warmup_before_ready.optimized import WarmupState


class ReadyAtOnce:
    """Same answers as ``Warmup``; the first real request pays for the initialisation."""

    def __init__(self, operation: Callable[[], object]) -> None:
        self._operation = operation

    def state(self) -> WarmupState:
        return WarmupState(True, "", 0, None)

    def wait(self) -> WarmupState:
        return self.state()
