"""Expressions a user might type into a calculator field."""

from __future__ import annotations

from velopt.reliability.size_prediction import ExpressionError, bounded_eval


def main() -> None:
    for expression in (
        "2 + 3 * 4",
        "2**64 - 1",
        "10 / 4",
        "'-' * 20",
        "9**9**9",
        "1 << 10**12",
        "'x' * 10**15",
        "((10**300)**30)**30",
        "'%999999999d' % 1",
        "__import__('os')",
    ):
        try:
            print(f"{expression:>22} = {bounded_eval(expression)}")
        except ExpressionError as error:
            print(f"{expression:>22} : refused, {error}")


if __name__ == "__main__":
    main()
