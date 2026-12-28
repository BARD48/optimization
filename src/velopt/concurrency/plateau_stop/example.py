"""The third round was the best one; the later ones only made it worse."""

from __future__ import annotations

from velopt.concurrency.plateau_stop import PlateauStop

COUNTS = [9, 6, 4, 3, 5, 3, 4, 8]


def main() -> None:
    stop: PlateauStop[int] = PlateauStop(patience=3)
    result = stop.run(0, lambda round_: round_ + 1, lambda round_: COUNTS[round_])
    print(f"{result.reason} after {result.rounds} rounds")
    print(f"delivered: round {result.best_round} with {result.failures} failures")
    print(f"a fixed number of rounds would have ended with {COUNTS[-1]}")


if __name__ == "__main__":
    main()
