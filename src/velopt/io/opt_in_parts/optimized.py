"""An answer that carries its heavy parts only if the request names them.

One producer serves many callers. A few need everything, most read two fields, and the picture, the
full history or the table is built, sent and parsed for all of them. If the request can name what
it needs, only that is built.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


class UnknownPart(ValueError):
    """The request names something that does not exist. The message lists what does."""


@dataclass(frozen=True)
class RequestedParts(Generic[T]):
    """``parts`` in the order of the producer. ``left_out`` are the parts one could ask for."""

    parts: dict[str, T]
    left_out: tuple[str, ...]


def requested_parts(
    always: Mapping[str, Callable[[], T]],
    optional: Mapping[str, Callable[[], T]],
    wanted: str | Iterable[str] | None = None,
) -> RequestedParts[T]:
    """Call the builders of the parts in ``always`` and of the ``optional`` ones that are wanted.

    ``wanted`` are names, also as one string with commas, the way they stand in an address. Order
    and repetition do not matter, and a part from ``always`` may be named. An empty string or an
    empty list asks for no optional part. ``None`` is a caller that says nothing, one from before
    the choice existed: it gets everything.

    Raises ``UnknownPart``, a ``ValueError``, for a name that does not exist, and ``ValueError`` if
    a part is both in ``always`` and in ``optional``. In both cases nothing has been built. An
    error of a builder passes through.
    """
    if both := always.keys() & optional.keys():
        raise ValueError(f"both always and optional: {', '.join(sorted(both))}")
    if wanted is None:
        chosen = set(optional)
    else:
        names = wanted.split(",") if isinstance(wanted, str) else wanted
        chosen = {name.strip() for name in names} - {""}
    if unknown := chosen - always.keys() - optional.keys():
        known = ", ".join(optional) or "none"
        raise UnknownPart(f"unknown: {', '.join(sorted(unknown))}; parts to ask for: {known}")
    builders = {**always, **{name: optional[name] for name in optional if name in chosen}}
    return RequestedParts(
        parts={name: build() for name, build in builders.items()},
        left_out=tuple(name for name in optional if name not in chosen),
    )
