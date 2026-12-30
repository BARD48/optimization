"""A table is built during warm-up, so the first request finds it."""

from __future__ import annotations

from velopt.reliability.warmup_before_ready import Warmup


def main() -> None:
    table: dict[int, int] = {}

    def square(number: int) -> int:
        if not table:
            print("  building the table (the one-off cost)")
            table.update((n, n * n) for n in range(10_000))
        return table[number]

    warmup = Warmup(lambda: square(0))
    print("start")
    state = warmup.wait()
    print(f"ready: {state.ready} after {state.attempts} attempt")
    print(f"first request: {square(12)} (nothing to build)")


if __name__ == "__main__":
    main()
