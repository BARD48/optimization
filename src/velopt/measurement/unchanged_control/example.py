"""A change that brings nothing, tested while the machine cools down."""

from __future__ import annotations

import random

from velopt.measurement.unchanged_control import ControlledWindow, adjusted_ratio


def windows(factor: float, speed: float, seed: int) -> list[ControlledWindow]:
    pick = random.Random(seed)
    return [
        ControlledWindow(
            cost=80 * factor * speed * pick.uniform(0.98, 1.02),
            control=10 * speed * pick.uniform(0.98, 1.02),
        )
        for _ in range(8)
    ]


def main() -> None:
    before = windows(1.0, speed=1.25, seed=1)
    after = windows(1.0, speed=1.0, seed=2)
    result = adjusted_ratio(before, after)
    print("the change does nothing, but the machine was slower during the first arm")
    print(f"  after / before:                   {result.raw:.2f}")
    print(f"  the control moved as well:        {result.drift:.2f}")
    print(f"  what the control cannot explain: {result.ratio:.2f}")

    strict = adjusted_ratio(before, after, max_shift=0.05)
    print("with windows left out in which the control moved by more than 5 %:")
    print(f"  {strict.ratio}: {strict.reason}")

    without = [ControlledWindow(window.cost, None) for window in after]
    print("without a control in the second arm:")
    print(f"  {adjusted_ratio(before, without).ratio}, no verdict")


if __name__ == "__main__":
    main()
