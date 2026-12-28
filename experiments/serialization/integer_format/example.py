"""Where the obvious shortcut is wrong, and the version with a proof is not."""

from __future__ import annotations

from experiments.serialization.integer_format import format_fixed


def shortcut(value: float) -> str:
    """Multiply, round, put the point back in. Right nearly always."""
    whole, part = divmod(round(value * 100), 100)
    return f"{whole}.{part:02}"


def main() -> None:
    values = [3.14159, 1.005, 1.115, 0.125, 1e15 + 0.3, -0.001]
    print("value".ljust(22), "formatter".rjust(20), "shortcut".rjust(20), "proven".rjust(20))
    for value, proven in zip(values, format_fixed(values, 2), strict=True):
        print(f"{value!r:<22} {value:>20.2f} {shortcut(value):>20} {proven:>20}")


if __name__ == "__main__":
    main()
