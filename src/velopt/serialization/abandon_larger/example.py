"""Compress a page of text in three ways and count how much input each way was given."""

from __future__ import annotations

import bz2
import zlib
from collections.abc import Callable, Iterator
from functools import partial
from typing import Any

from velopt.bench.data import text
from velopt.serialization.abandon_larger import compressed, smallest


def main() -> None:
    data = text(60_000).encode()
    ways: dict[str, Callable[[], Any]] = {
        "zlib 9": partial(zlib.compressobj, 9),
        "zlib 1": partial(zlib.compressobj, 1),
        "zlib, Huffman codes only": partial(zlib.compressobj, 9, strategy=zlib.Z_HUFFMAN_ONLY),
    }
    given = dict.fromkeys(ways, 0)

    def source(name: str) -> Iterator[bytes]:
        for at in range(0, len(data), 4096):
            block = data[at : at + 4096]
            given[name] += len(block)
            yield block

    found = smallest([compressed(new, partial(source, name)) for name, new in ways.items()])
    print(f"{len(data)} bytes in, {len(found.data)} out, by {list(ways)[found.index]}")
    for name, count in given.items():
        print(f"{name:26} was given {count} bytes")
    names = [*ways, "bz2"]
    every = [compressed(new, data) for new in (*ways.values(), bz2.BZ2Compressor)]
    print(f"with bz2 added, the winner is {names[smallest(every).index]}")


if __name__ == "__main__":
    main()
