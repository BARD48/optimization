"""Is every line of a file valid JSON? One answer, two ways to find it, chosen by the size.

Reading everything first is quick for a small file and dangerous for a large one. Reading line by
line needs little memory, but has a cost per line. Two ways usually also mean two opinions about
the odd cases. Here they cannot differ: the quick way may only say "all is well". Whenever it
cannot say that, the careful way decides.
"""

from __future__ import annotations

import json
import os
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, BinaryIO, NoReturn

#: Looks at one value and returns what is wrong with it, or ``None``.
Check = Callable[[Any], str | None]


@dataclass(frozen=True)
class LinesVerdict:
    """``lines`` were good. If ``error`` is set, it was found in the next one, ``line``.

    ``column`` is the character in that line, from 1, or ``None`` if the error has no such place.
    """

    lines: int
    error: str | None = None
    line: int | None = None
    column: int | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def check_lines(
    source: str | os.PathLike[str] | BinaryIO,
    *,
    whole_below: int = 1024 * 1024,
    max_line: int = 8 * 1024 * 1024,
    check: Check | None = None,
) -> LinesVerdict:
    """Look for the first line of ``source`` that is not one JSON value in UTF-8.

    ``source`` is a path, or a seekable binary file that is read from its current position and stays
    open. Up to ``whole_below`` bytes are checked in one go, anything larger line by line, so that
    one line at a time is in memory. The verdict does not depend on this.

    Only ``\\n`` ends a line, and the last one may do without. Refused are empty lines, ``NaN`` and
    ``Infinity``, and lines of more than ``max_line`` bytes. ``check`` is called once for each value
    in order, up to the first error, and returns a message if the value is wrong.

    ``OSError`` when reading fails; whatever ``check`` raises is passed on. Safe in any thread with
    a file of its own. It blocks: in async code call it with ``asyncio.to_thread``.
    """
    if whole_below < 0 or max_line < 1:
        raise ValueError("whole_below must not be negative and max_line at least 1")
    if isinstance(source, (str, os.PathLike)):
        with open(source, "rb") as file:
            return _check(file, whole_below, max_line, check)
    return _check(source, whole_below, max_line, check)


def _check(file: BinaryIO, whole_below: int, max_line: int, check: Check | None) -> LinesVerdict:
    begin = file.tell()
    size = file.seek(0, os.SEEK_END) - begin
    file.seek(begin)
    if size <= whole_below:
        values = _all_at_once(file.read(max(size, 0)), max_line)
        if values is not None:
            for number, value in enumerate(values if check else (), 1):
                message = check(value) if check else None
                if message is not None:
                    return LinesVerdict(number - 1, message, number)
            return LinesVerdict(len(values))
        file.seek(begin)
    number = 0
    while line := file.readline(max_line + 1):
        value, message, column = _one(line, max_line)
        if message is None and check is not None:
            message = check(value)
        if message is not None:
            return LinesVerdict(number, message, number + 1, column)
        number += 1
    return LinesVerdict(number)


def _refuse(name: str) -> NoReturn:
    raise ValueError(f"{name} is not JSON")


_decoder = json.JSONDecoder(parse_constant=_refuse)


def _all_at_once(data: bytes, max_line: int) -> list[Any] | None:
    """The value of every line if all are valid, else ``None``. Never says where the error is.

    The lines are parsed as one array, with a marker between each two of them. If all markers come
    out where they belong, exactly one value stood between them, so every line is one value by
    itself. Lines such as ``1, 2`` or ``[1`` and ``2]`` move a marker. The marker is random, so no
    input can contain it on purpose.
    """
    if not data:
        return []
    body = data.removesuffix(b"\n")
    if max(map(len, body.split(b"\n"))) > max_line:
        return None
    marker = secrets.token_hex(16)
    try:
        text = body.decode("utf-8").replace("\n", f',"{marker}",')
        found = _decoder.decode(f"[{text}]")
    except (ValueError, RecursionError):
        return None
    between = body.count(b"\n")
    if len(found) != 2 * between + 1 or found[1::2] != [marker] * between:
        return None
    return found[::2]


def _one(line: bytes, max_line: int) -> tuple[Any, str | None, int | None]:
    """The value of a line, or what is wrong with it and at which character."""
    line = line.removesuffix(b"\n")
    if len(line) > max_line:
        return None, f"more than {max_line} bytes", None
    try:
        text = line.decode("utf-8")
    except UnicodeDecodeError as error:
        return None, "not UTF-8", len(line[: error.start].decode("utf-8")) + 1
    if not text.strip():
        return None, "empty line", None
    try:
        return _decoder.decode(text), None, None
    except json.JSONDecodeError as error:
        return None, error.msg, error.pos + 1
    except RecursionError:
        return None, "nested too deeply", None
    except ValueError as error:  # NaN, or a number with too many digits
        return None, str(error), None
