"""The usual way: alert when somebody reports an error."""

from __future__ import annotations

from collections.abc import Callable


class ErrorAlerts:
    """One alert at the first error of a name and one when it reports success again."""

    def __init__(self, alert: Callable[[str, str], object]) -> None:
        self._alert = alert
        self._failing: set[str] = set()

    def report(self, name: str, ok: bool) -> None:
        if not ok and name not in self._failing:
            self._failing.add(name)
            self._alert(name, "failing")
        elif ok and name in self._failing:
            self._failing.remove(name)
            self._alert(name, "recovered")
