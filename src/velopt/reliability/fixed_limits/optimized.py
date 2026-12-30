"""Merges options from outside into settings without letting them widen a protective limit.

The rule for each setting stands next to it, in the dataclass: free, fixed, or only to be changed in
the safe direction. :func:`merge_options` is the one place that applies the rules, so a new way to
pass options cannot forget one.
"""

from __future__ import annotations

import dataclasses
import functools
import sys
import types
import typing
from collections.abc import Mapping
from typing import Any, TypeVar

T = TypeVar("T")

_RULE = "fixed_limits"
_ONLY = {"fixed": "is fixed", "only down": "may only go down", "only up": "may only go up"}
_PLAIN: tuple[Any, ...] = (bool, int, str, type(None))


class OptionRefused(ValueError):
    """An option must not have this value. ``path`` names it, with dots for nested settings."""

    def __init__(self, path: str, reason: str) -> None:
        super().__init__(f"{path}: {reason}")
        self.path, self.reason = path, reason


def fixed(default: Any = dataclasses.MISSING, **options: Any) -> Any:
    """A field that no option can change. Its own value is accepted.

    Like the next two, it stands where ``dataclasses.field()`` would, and takes its arguments.
    """
    return _field("fixed", default, options)


def only_down(default: Any = dataclasses.MISSING, **options: Any) -> Any:
    """A field that options may lower: a maximum, a time limit, a set of what is allowed.

    A set may lose members, and ``True`` may become ``False``. ``None`` stands for "no limit":
    options can put a limit in its place, but not remove one.
    """
    return _field("only down", default, options)


def only_up(default: Any = dataclasses.MISSING, **options: Any) -> Any:
    """A field that options may raise: a minimum, a protection that may be switched on.

    A set may gain members, and ``False`` may become ``True``. ``None`` means "no limit" as above.
    """
    return _field("only up", default, options)


def merge_options(settings: T, options: Mapping[str, Any]) -> T:
    """Return new settings with ``options`` applied, or raise :class:`OptionRefused`.

    ``settings`` is an instance of a frozen dataclass and is not changed. Its fields are ``bool``,
    ``int``, ``float``, ``str``, ``None``, ``Literal``, ``tuple[X, ...]``, ``frozenset[X]``, unions
    of these, or other such dataclasses, for which the option is again a mapping. Any other type is
    a ``TypeError``, when an option for it comes.

    Types are exact: ``True`` is no number, ``"5"`` is no 5, and 5.0 is no ``int``. Only a whole
    number for a ``float`` is converted; ``nan`` and infinity are refused. Either all options are
    applied or none. The result can be the base for the next merge, which then can only narrow it.
    """
    return _merge(settings, options, "")


def _field(rule: str, default: Any, options: dict[str, Any]) -> Any:
    metadata = {**(options.pop("metadata", None) or {}), _RULE: rule}
    return dataclasses.field(default=default, metadata=metadata, **options)


def _merge(settings: Any, options: object, path: str) -> Any:
    if not isinstance(options, Mapping):
        raise OptionRefused(path or "options", f"needs names and values, not {_show(options)}")
    kind: type = type(settings)
    known = _fields(kind)
    changed = {}
    for name, value in options.items():
        place = f"{path}.{name}"[:100] if path else str(name)[:100]
        if name not in known:
            raise OptionRefused(place, "there is no such option")
        rule, hint = known[name]
        current = getattr(settings, name)
        if dataclasses.is_dataclass(current):
            new = _merge(current, value, place)
        else:
            new = _checked(hint, value, place)
        if rule and not _allowed(rule, current, new):
            reason = f"{_show(new)} is refused: the setting is {_show(current)} and {_ONLY[rule]}"
            raise OptionRefused(place, reason)
        changed[name] = new
    try:
        return dataclasses.replace(settings, **changed)
    except ValueError as error:  # from a check in __post_init__
        raise OptionRefused(path or "options", str(error)) from error


@functools.lru_cache(maxsize=256)
def _fields(kind: type) -> dict[str, tuple[str | None, Any]]:
    """Rule and type of each field that can be set."""
    if not (dataclasses.is_dataclass(kind) and kind.__dataclass_params__.frozen):  # type: ignore[attr-defined]
        raise TypeError(f"{kind.__name__} must be a frozen dataclass")
    hints = typing.get_type_hints(kind)
    return {
        field.name: (field.metadata.get(_RULE), hints[field.name])
        for field in dataclasses.fields(kind)
        if field.init
    }


def _allowed(rule: str, current: Any, new: Any) -> bool:
    if new == current and isinstance(new, bool) == isinstance(current, bool):
        return True
    if rule == "fixed" or new is None:
        return False
    if current is None:
        return True
    if not all(isinstance(value, bool | int | float | frozenset) for value in (current, new)):
        raise TypeError(f"{rule!r} is for numbers, booleans and sets, not for {_show(current)}")
    return bool(new <= current if rule == "only down" else new >= current)


def _checked(hint: Any, value: Any, path: str) -> Any:
    """The value in the type of the field."""
    origin, arguments = typing.get_origin(hint), typing.get_args(hint)
    if origin in (typing.Union, types.UnionType):
        for option in arguments:
            try:
                return _checked(option, value, path)
            except OptionRefused:
                continue
    elif origin is typing.Literal:
        for choice in arguments:
            if type(value) is type(choice) and value == choice:
                return choice
    elif origin is frozenset or (origin is tuple and arguments[1:] == (...,)):
        kinds: tuple[type, ...] = (list, tuple)
        if origin is frozenset:
            kinds += (set, frozenset)
        if type(value) in kinds:
            return origin(_checked(arguments[0], item, path) for item in value)
    elif hint is float:
        if type(value) in (int, float) and abs(value) <= sys.float_info.max:  # also not for nan
            return float(value)
    elif hint in _PLAIN:
        if type(value) is hint:
            return value
    else:
        raise TypeError(f"{path}: options of type {hint!r} are not supported")
    wanted = getattr(hint, "__name__", str(hint)) if origin is None else str(hint)
    raise OptionRefused(path, f"needs {wanted}, not {_show(value)}")


def _show(value: object) -> str:
    """Options come from outside: keep the message short."""
    text = repr(value)
    return text if len(text) <= 60 else f"{text[:57]}..."
