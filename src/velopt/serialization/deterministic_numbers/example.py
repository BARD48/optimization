"""The same three values, written by three habits and by one contract."""

from __future__ import annotations

from velopt.serialization.deterministic_numbers import baseline, format_number


def main() -> None:
    print(f"{'value':>8}  {'usual texts':64} one contract")
    for value in (1, 0.1, 1e16):
        usual = [baseline.format_number(value, habit) for habit in range(3)]
        print(f"{value!r:>8}  {', '.join(usual):64} {format_number(value)}")
    print(f"1 and 1.0 agree: {format_number(1) == format_number(1.0)}")
    print(f"two decimals of 2.675: {format_number(2.675, decimals=2)}")
    print(f"-0.001 with two decimals: {format_number(-0.001, decimals=2)}", end=", or ")
    print(format_number(-0.001, decimals=2, keep_negative_zero=False))
    for value in (float("nan"), 2**53 + 1):
        try:
            format_number(value)
        except ValueError as error:
            print(f"refused: {error}")


if __name__ == "__main__":
    main()
