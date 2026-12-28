"""Settings that change while the program runs, but never under a request's feet.

All settings of one version are loaded, checked and frozen together, and then become current with
one assignment. Whoever took the previous version keeps it until it is done. Reading costs an
attribute access: the store is asked only when somebody says that it changed, and now and then in
case that message got lost.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Generic, TypeVar

S = TypeVar("S")

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SettingsSnapshot(Generic[S]):
    version: int
    value: S


def freeze(value: Any) -> Any:
    """A read-only copy: mappings become read-only views, lists tuples, sets frozensets."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: freeze(item) for key, item in value.items()})
    if isinstance(value, list | tuple) and type(value) in (list, tuple):  # not named tuples
        return tuple(freeze(item) for item in value)
    if isinstance(value, set):
        return frozenset(value)
    return value


def _report(error: Exception) -> None:
    # The type only: the text may quote a setting that is a secret.
    _logger.warning("new settings rejected, the old ones stay: %s", type(error).__name__)


class LiveSettings(Generic[S]):
    """The current settings, always complete and valid.

    ``load`` reads all settings from the store. ``validate`` checks them and may turn them into an
    object of your own; it raises to reject them. What it returns is passed through :func:`freeze`.
    The first version is loaded here, and an error then goes to the caller: there is no older
    version to keep.

    With ``start`` (or as a context manager) a daemon thread refreshes after every ``notify`` and
    otherwise every ``poll`` seconds. ``current`` may be read from any thread or task, without lock.
    """

    def __init__(
        self,
        load: Callable[[], Mapping[str, Any]],
        *,
        validate: Callable[[Mapping[str, Any]], S] | None = None,
        poll: float = 60.0,
        on_reject: Callable[[Exception], object] = _report,
    ) -> None:
        if poll <= 0:
            raise ValueError("poll must be above 0")
        self._load, self._validate, self._poll, self._on_reject = load, validate, poll, on_reject
        self._refreshing = threading.Lock()
        self._wake = threading.Event()
        self._stopping = False
        self._watcher: threading.Thread | None = None
        self._last_error: Exception | None = None
        self._current: SettingsSnapshot[S] = SettingsSnapshot(1, self._read())

    @property
    def current(self) -> SettingsSnapshot[S]:
        """Take it once at the beginning of a request, and use only that during the request."""
        return self._current

    @property
    def last_error(self) -> Exception | None:
        """Why the latest refresh was rejected; ``None`` if it was not."""
        return self._last_error

    def refresh(self) -> bool:
        """Load now. Returns whether a new version became current.

        If loading or validation fails, the current version stays, ``on_reject`` is called and the
        answer is ``False``. Equal settings are not a new version. Refreshes run one at a time, so
        an older reading never replaces a newer one.
        """
        with self._refreshing:
            try:
                value = self._read()
            except Exception as error:
                self._last_error = error.with_traceback(None)
                self._on_reject(error)
                return False
            self._last_error = None
            if value == self._current.value:
                return False
            self._current = SettingsSnapshot(self._current.version + 1, value)
            return True

    def notify(self) -> None:
        """Say that the store changed. Returns at once; many calls may lead to one refresh."""
        self._wake.set()

    def start(self) -> None:
        if self._watcher is not None:
            raise RuntimeError("already started")
        self._stopping = False
        self._watcher = threading.Thread(target=self._watch, name="live settings", daemon=True)
        self._watcher.start()

    def stop(self, timeout: float = 5.0) -> None:
        """End the thread, waiting for a refresh in progress. The settings stay readable."""
        watcher, self._watcher = self._watcher, None
        if watcher is not None:
            self._stopping = True
            self._wake.set()
            watcher.join(timeout)

    def __enter__(self) -> LiveSettings[S]:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()

    def _read(self) -> S:
        loaded = self._load()
        checked: S = freeze(self._validate(loaded) if self._validate else loaded)
        return checked

    def _watch(self) -> None:
        while True:
            self._wake.wait(self._poll)
            # Cleared before loading: a change that is announced meanwhile causes one more round.
            self._wake.clear()
            if self._stopping:
                return
            try:
                self.refresh()
            except Exception as error:  # from ``on_reject``; the watch must go on
                _logger.warning("on_reject failed: %s", type(error).__name__)
