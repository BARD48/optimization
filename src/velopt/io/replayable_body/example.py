"""Send a small and a large body over a line that breaks the first time."""

from __future__ import annotations

from collections.abc import Iterator

from velopt.io.replayable_body import BodyNotReplayable, ReplayableBody


def _rows(count: int) -> Iterator[bytes]:
    for number in range(count):
        yield b"row %06d\n" % number


def main() -> None:
    for count in (100, 100_000):
        body = ReplayableBody(_rows(count), limit=64 * 1024)
        print(f"{count:,} rows: replayable {body.replayable}, length {body.length}")
        first = next(iter(body))
        print(f"  the line breaks after {first!r}")
        try:
            print(f"  second attempt sends {sum(map(len, body)):,} bytes from the start")
        except BodyNotReplayable as error:
            print(f"  second attempt: {error}")


if __name__ == "__main__":
    main()
