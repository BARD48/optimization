"""Leave trace points in the code and pay for them only while somebody listens.

Tracing is off most of the time, yet many trace points still read the clock, format their
attributes and build a record, only for an exporter that is not there to drop it. Here a tracer
without an exporter hands out one shared span that does nothing, and attributes may be functions
that are called only for a record that is really exported.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SpanRecord:
    """What is exported. ``start`` is on the tracer's clock; ``error`` names an exception's type."""

    name: str
    start: float
    seconds: float
    attributes: dict[str, Any]
    error: str | None


Exporter = Callable[[SpanRecord], None]


class _NoSpan:
    """Stands in for every span while tracing is off. It has no state, so one is enough."""

    __slots__ = ()

    def set(self, name: str, value: Any) -> None:
        return

    def __enter__(self) -> _NoSpan:
        return self

    def __exit__(self, *error: object) -> None:
        return


_NO_SPAN = _NoSpan()


class _Span:
    __slots__ = ("_attributes", "_export", "_name", "_start", "_tracer")

    def __init__(
        self, tracer: Tracer, export: Exporter, name: str, attributes: dict[str, Any]
    ) -> None:
        self._tracer, self._export = tracer, export
        self._name, self._attributes = name, attributes
        self._start = 0.0

    def set(self, name: str, value: Any) -> None:
        """Add an attribute; a function is called at the end of the span."""
        self._attributes[name] = value

    def __enter__(self) -> _Span:
        self._start = self._tracer._clock()
        return self

    def __exit__(self, kind: type[BaseException] | None, *error: object) -> None:
        seconds = self._tracer._clock() - self._start
        try:
            ready = {
                name: value() if callable(value) else value
                for name, value in self._attributes.items()
            }
            self._export(
                SpanRecord(self._name, self._start, seconds, ready, kind.__name__ if kind else None)
            )
        except Exception:
            self._tracer.lost += 1


class Tracer:
    """Hands out spans: ``with tracer.span("parse", size=len(text)) as span:``.

    ``export`` receives each finished span in the thread that ran it; ``None`` switches tracing
    off. It can be changed at any time; spans that are open keep the exporter they began with.
    Tracing never changes the traced code: an attribute or an exporter that raises loses the
    record and is counted in ``lost`` (approximately, when several threads fail at once).
    """

    def __init__(
        self, export: Exporter | None = None, *, clock: Callable[[], float] = time.perf_counter
    ) -> None:
        self.export = export
        self.lost = 0
        self._clock = clock

    @property
    def enabled(self) -> bool:
        return self.export is not None

    def span(self, name: str, /, **attributes: Any) -> _Span | _NoSpan:
        """A context manager for one span. Give attributes that cost something as functions."""
        export = self.export
        if export is None:
            return _NO_SPAN
        return _Span(self, export, name, attributes)
