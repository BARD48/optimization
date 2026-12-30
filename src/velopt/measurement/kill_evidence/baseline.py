"""The usual way: believe the exit code."""

from __future__ import annotations

#: SIGKILL as Python reports it, and as shells and containers do.
SIGKILL_CODES = (-9, 137)


def killed_for_memory(exit_code: int | None) -> bool:
    """Whether the main process ended by SIGKILL. Says nothing about children or the sender."""
    return exit_code in SIGKILL_CODES
