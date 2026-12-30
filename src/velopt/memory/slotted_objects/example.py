"""Compare a record with and without slots, and catch a subclass that loses them."""

from __future__ import annotations

from functools import partial

from velopt.memory._held import allocated_by
from velopt.memory.slotted_objects import Reading, baseline, slotted_fields_missing


class Forgetful(Reading):
    """No ``__slots__`` here, so its instances have a dictionary again."""


def _thousand(cls: type) -> list[object]:
    return [cls("s1", 0.5, 1.5) for _ in range(1000)]


def main() -> None:
    for name, cls in (("plain", baseline.Reading), ("slots", Reading)):
        size = allocated_by(partial(_thousand, cls))
        print(f"{name}: about {size // 1000} bytes for each record in a list")
    one = Reading("s1", 0.5, 20.5)
    print(one, "equal:", one == Reading("s1", 0.5, 20.5))
    try:
        one.colour = "red"  # type: ignore[attr-defined]
    except AttributeError as error:
        print("refused:", error)
    print(
        "classes to repair:",
        slotted_fields_missing(one),
        slotted_fields_missing(Forgetful("a", 1, 2)),
    )


if __name__ == "__main__":
    main()
