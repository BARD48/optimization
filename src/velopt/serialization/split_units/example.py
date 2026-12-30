"""One document with everything that can go wrong: long paragraphs, a table row, an endless word."""

from __future__ import annotations

from velopt.serialization.split_units import split_bounded

DOCUMENT = (
    "Opening hours\n\n"
    "The desk is open from nine to five. On Fridays it closes at noon! Late? Ring twice.\n\n"
    "name;room;phone\nreading room;12;100\nwriting room;14;101\n\n"
    "key=" + "0123456789abcdef" * 6
)


def main() -> None:
    limit = 70
    parts = split_bounded(DOCUMENT, limit)
    print(f"{len(DOCUMENT)} characters, at most {limit} in a part:")
    for part in parts:
        print(f"  {len(part):3} {part!r}")
    print("joined again it is the same document:", "".join(parts) == DOCUMENT)

    in_bytes = split_bounded("süß " * 40, limit, measure=lambda piece: len(piece.encode()))
    print("bytes per part:", [len(part.encode()) for part in in_bytes])


if __name__ == "__main__":
    main()
