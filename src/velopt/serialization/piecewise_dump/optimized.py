"""Write a large JSON array in pieces, so that neither its text nor its bytes are ever complete."""

from __future__ import annotations

import json
import os
import secrets
from collections.abc import Callable, Iterable, Iterator
from itertools import islice
from pathlib import Path
from typing import Any, BinaryIO


def _pieces(items: Iterable[Any], batch: int, options: dict[str, Any]) -> Iterator[bytes]:
    encoder = json.JSONEncoder(**options)
    rest = iter(items)
    before = "["
    while group := list(islice(rest, batch)):
        # A list of the group is one call of the C encoder; its own brackets are left out.
        yield (before + encoder.encode(group)[1:-1]).encode()
        before = encoder.item_separator
    yield b"[]" if before == "[" else b"]"


def write_json_array(
    target: str | os.PathLike[str] | BinaryIO,
    items: Iterable[Any],
    *,
    batch: int = 256,
    ensure_ascii: bool = True,
    separators: tuple[str, str] | None = None,
    sort_keys: bool = False,
    default: Callable[[Any], Any] | None = None,
) -> int:
    """Write ``items`` as one JSON array and return the number of bytes.

    The bytes equal ``json.dumps(list(items), ...).encode()`` with the same options. ``items`` can
    be a generator; at most ``batch`` items and their text are held at a time.

    ``target`` is a path or a binary file object. **With a path**, the array is written to a new
    file next to it, which takes the place of ``target`` when it is complete. If anything fails,
    that file is removed, an existing ``target`` stays as it was, and the error is raised. Nothing
    is forced to disk (no ``fsync``). **With a file object**, what was written before an error
    stays there; the object is neither flushed nor closed, and it must write all it is given, as
    buffered files do.

    Raises ``ValueError`` if ``batch`` is less than 1, and passes on the errors of ``items``, of the
    JSON encoder and of the file. It blocks while it writes: call it from a thread in async code.
    """
    if batch < 1:
        raise ValueError(f"batch must be at least 1, not {batch}")
    options = {
        "ensure_ascii": ensure_ascii,
        "separators": separators,
        "sort_keys": sort_keys,
        "default": default,
    }
    if not isinstance(target, str | os.PathLike):
        return _write(target, _pieces(items, batch, options))
    path = Path(target)
    unfinished = path.with_name(f"{path.name}.{secrets.token_hex(4)}.part")
    try:
        with open(unfinished, "xb") as file:
            size = _write(file, _pieces(items, batch, options))
        os.replace(unfinished, path)
    except BaseException:
        unfinished.unlink(missing_ok=True)
        raise
    return size


def _write(file: BinaryIO, pieces: Iterable[bytes]) -> int:
    size = 0
    for piece in pieces:
        file.write(piece)
        size += len(piece)
    return size
