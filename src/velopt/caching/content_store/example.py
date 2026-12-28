"""A job stops in the middle and is started again; then one of its files is damaged."""

from __future__ import annotations

import tempfile
from functools import partial
from pathlib import Path

from velopt.caching.content_store import ContentStore


def main() -> None:
    documents = [f"document {number}".encode() for number in range(6)]
    computed: list[bytes] = []

    def convert(document: bytes) -> bytes:
        computed.append(document)
        return document.upper()

    def job(folder: str, stop_after: int | None = None, **settings: object) -> int:
        """One run in what could be a new process; returns how much it had to compute."""
        store = ContentStore(folder, "converted", version="1", max_bytes=1_000_000)
        computed.clear()
        for document in documents[:stop_after]:
            result = store.get_or_compute(document, settings, partial(convert, document))
            if result != document.upper():
                raise RuntimeError("a wrong result")
        return len(computed)

    with tempfile.TemporaryDirectory() as folder:
        print(f"first run, stopped after 4 of 6: {job(folder, stop_after=4)} computed")
        print(f"started again:                   {job(folder)} computed")
        print(f"once more:                       {job(folder)} computed")
        print(f"with another setting:            {job(folder, language='de')} computed")
        damaged = next(Path(folder, "converted").glob("*.entry"))
        damaged.write_bytes(damaged.read_bytes()[:-3])
        again = job(folder) + job(folder, language="de")
        print(f"one file cut off, both again:    {again} computed")


if __name__ == "__main__":
    main()
