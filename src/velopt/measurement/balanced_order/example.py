"""Four equal variants, of which A leaves something behind that slows the next one down."""

from __future__ import annotations

from collections.abc import Sequence

from velopt.measurement.balanced_order import balanced_orders
from velopt.measurement.balanced_order.baseline import rotated_orders


def show(title: str, orders: Sequence[Sequence[str]]) -> None:
    print(title)
    seconds: dict[str, list[float]] = {name: [] for name in "ABCD"}
    for order in orders:
        for place, name in enumerate(order):
            after_a = place > 0 and order[place - 1] == "A"
            seconds[name].append(14.0 if after_a else 10.0)
        print("  " + " ".join(order))
    means = ", ".join(f"{name} {sum(s) / len(s):.0f}" for name, s in seconds.items())
    print(f"  mean seconds: {means}")


def main() -> None:
    show("rotated: B follows A three times and looks slow", rotated_orders("ABCD"))
    show("balanced: B, C and D follow A once each", balanced_orders("ABCD"))


if __name__ == "__main__":
    main()
