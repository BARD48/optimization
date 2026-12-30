"""Copy stored vectors from one table to another."""

from __future__ import annotations

import time

from velopt.bench.data import vectors
from velopt.vectors.pass_stored_text import baseline, copy_vector_text


def main() -> None:
    rows = ["[" + ",".join(map(repr, vector)) + "]" for vector in vectors(100, 1024)]
    start = time.perf_counter()
    usual = [baseline.copy_vector_text(row) for row in rows]
    middle = time.perf_counter()
    copied = [copy_vector_text(row, dims=1024) for row in rows]
    end = time.perf_counter()
    print("100 stored vectors of 1024 components")
    print(f"read and write again: {(middle - start) * 1000:6.1f} ms")
    print(f"check and pass on:    {(end - middle) * 1000:6.1f} ms, same text: {usual == copied}")
    print(f"digits as stored: {copy_vector_text('[0.10,1e0]')}", end=", ")
    print(f"written again: {baseline.copy_vector_text('[0.10,1e0]')}")
    for text in ("[1.0,2.0", "[1.0, nan]", "[1.0);DROP"):
        try:
            copy_vector_text(text)
        except ValueError as error:
            print(f"{text!r}: {error}")


if __name__ == "__main__":
    main()
