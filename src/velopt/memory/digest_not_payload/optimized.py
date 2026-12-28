"""Remember that a payload was seen, not the payload.

The digest is taken over an encoding in which two different values can never look alike: every
value begins with a mark of its type, and everything of variable size with its length. Joining the
parts of a value to a string instead, as in ``f"{a}{b}"``, makes ``("ab", "c")`` and ``("a", "bc")``
the same.
"""

from __future__ import annotations

import struct
import threading
from collections import OrderedDict
from collections.abc import Callable
from hashlib import blake2b
from operator import itemgetter
from typing import Any


def _feed(value: Any, update: Callable[[bytes], Any]) -> None:
    """Hand the encoding of ``value`` to ``update``, piece by piece."""
    kind = type(value)
    if value is None:
        update(b"0")
    elif kind is bool:
        update(b"T" if value else b"F")
    elif kind is float:
        update(struct.pack(">cd", b"D", value))
    elif kind is int:
        raw = value.to_bytes(value.bit_length() // 8 + 1, "big", signed=True)
        update(struct.pack(">cQ", b"I", len(raw)) + raw)
    elif kind is str or kind is bytes:
        raw = value if kind is bytes else value.encode("utf-8", "surrogatepass")
        update(struct.pack(">cQ", b"S" if kind is str else b"B", len(raw)))
        update(raw)
    elif kind is list or kind is tuple:
        update(struct.pack(">cQ", b"L" if kind is list else b"U", len(value)))
        for item in value:
            _feed(item, update)
    elif kind is dict:
        update(struct.pack(">cQ", b"M", len(value)))
        entries = []
        for key, item in value.items():
            parts: list[bytes] = []
            _feed(key, parts.append)
            entries.append((b"".join(parts), item))
        for encoded_key, item in sorted(entries, key=itemgetter(0)):
            update(encoded_key)
            _feed(item, update)
    else:
        raise TypeError(f"no canonical form for {kind.__name__}; convert it to a plain type first")


def canonical_digest(value: Any, size: int = 16) -> bytes:
    """Return a BLAKE2b digest of ``size`` bytes (16 to 64) that identifies ``value``.

    Takes ``None``, ``bool``, ``int``, ``float``, ``str``, ``bytes``, and lists, tuples and
    dictionaries of them. ``1``, ``1.0``, ``True`` and ``"1"`` differ, and so do a list and a tuple;
    the order of a dictionary's keys makes no difference. The digest is the same in every process
    and on every machine. Other types, subclasses included, raise ``TypeError``.
    """
    if not 16 <= size <= 64:
        raise ValueError("a digest needs 16 to 64 bytes")
    hasher = blake2b(digest_size=size)
    _feed(value, hasher.update)
    return hasher.digest()


class SeenDigests:
    """A set that knows which payloads it has seen, at a fixed size for each.

    With ``max_entries`` it forgets the payload that has not been seen for the longest time; that
    one counts as new when it comes again. Safe to use from several threads.
    """

    def __init__(self, max_entries: int | None = None, *, digest_size: int = 16) -> None:
        if max_entries is not None and max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        canonical_digest(None, digest_size)  # refuses a wrong size now and not at the first use
        self._max_entries = max_entries
        self._size = digest_size
        # Only a bounded set needs the order; a plain dictionary is slow at dropping its oldest.
        self._seen: dict[bytes, None] = {} if max_entries is None else OrderedDict()
        self._lock = threading.Lock()

    def add(self, payload: Any) -> bool:
        """Remember ``payload``. Return ``True`` if it is new, ``False`` if it is a repeat."""
        digest = canonical_digest(payload, self._size)
        with self._lock:
            new = digest not in self._seen
            self._seen[digest] = None
            if isinstance(self._seen, OrderedDict) and self._max_entries is not None:
                self._seen.move_to_end(digest)
                if len(self._seen) > self._max_entries:
                    self._seen.popitem(last=False)
        return new

    def __contains__(self, payload: Any) -> bool:
        """Whether ``payload`` is known. Changes nothing."""
        return canonical_digest(payload, self._size) in self._seen

    def __len__(self) -> int:
        return len(self._seen)
