"""Count the upper case letters of a text with ``toupper``, one call per character."""

from __future__ import annotations

import ctypes
import sys
from typing import Any

from velopt.native.kept_lock import baseline, keep_lock

#: The C library of this system, by a way that works without a compiler or other tools.
C_LIBRARY = "ucrtbase" if sys.platform == "win32" else None


def main() -> None:
    library = ctypes.CDLL(C_LIBRARY, use_errno=True)
    signatures: dict[str, tuple[list[Any], Any]] = {
        "isupper": ([ctypes.c_int], ctypes.c_int),
        "strlen": ([ctypes.c_char_p], ctypes.c_size_t),
    }
    held = keep_lock(library, signatures)
    usual = baseline.bind(library, signatures)
    text = b"Keep The Lock across tiny calls"
    print(f"strlen: {held['strlen'](text)}")
    for name, functions in (("released", usual), ("kept", held)):
        isupper = functions["isupper"]
        print(f"lock {name:8}: {sum(1 for byte in text if isupper(byte))} upper case letters")


if __name__ == "__main__":
    main()
