"""Pass a stream through and read the count at its end."""

from __future__ import annotations

import json
from collections.abc import Iterator

from velopt.serialization.tail_reader import TailBuffer, TailTooShort


def events(count: int) -> Iterator[bytes]:
    for number in range(count):
        yield b'data: {"piece": "word %d "}\n\n' % number
    yield b'data: {"usage"'  # chunks do not end where events end
    yield b': {"units": 1234}}\n\n'


def main() -> None:
    tail, sent = TailBuffer(256), 0
    for chunk in events(50_000):
        sent += len(chunk)  # here the chunk would go on to the reader
        tail.feed(chunk)
    last = tail.after_last(b"data: ")
    print(f"{sent:,} bytes passed through, {len(tail.tail)} kept")
    print(f"last event: {json.loads(last or b'null')}")
    print(f"no such marker in a short stream: {short().after_last(b'usage')!r}")
    try:
        tail.after_last(b"error: ")
    except TailTooShort as error:
        print(f"not known: {error}")


def short() -> TailBuffer:
    tail = TailBuffer(256)
    tail.feed(b"data: {}\n\n")
    return tail


if __name__ == "__main__":
    main()
