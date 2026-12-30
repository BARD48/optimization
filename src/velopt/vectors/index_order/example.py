"""Answers that arrive in any order, and four that must not be accepted."""

from __future__ import annotations

from typing import Any

from velopt.vectors.index_order import order_by_index


def main() -> None:
    answers = [{"index": 2, "text": "c"}, {"index": 0, "text": "a"}, {"index": 1, "text": "b"}]
    print("ordered:", [answer["text"] for answer in order_by_index(answers, count=3)])
    pairs = [(1, "second"), (0, "first")]
    print("pairs:  ", order_by_index(pairs, index=lambda pair: pair[0]))
    faults: list[tuple[str, list[Any]]] = [
        ("one is missing", [0, 2]),
        ("one is repeated", [0, 0]),
        ("not an integer", [0, 1.0]),
        ("a boolean", [False, True]),
    ]
    for name, indexes in faults:
        try:
            order_by_index([{"index": index} for index in indexes])
        except ValueError as error:
            print(f"{name}: {error}")


if __name__ == "__main__":
    main()
