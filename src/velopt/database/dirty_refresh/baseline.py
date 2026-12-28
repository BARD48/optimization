"""The usual way: every process refreshes whenever its timer fires."""

from __future__ import annotations

from collections.abc import Callable


def refresh_every_time(action: Callable[[], object]) -> bool:
    """Nothing is known about earlier refreshes or about changes, so the action always runs."""
    action()
    return True
