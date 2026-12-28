"""The load rises and falls; new requests get less while it is high."""

from __future__ import annotations

from velopt.concurrency.load_dependent_effort import EffortGovernor, Mark


def main() -> None:
    load = 0.0
    governor = EffortGovernor(
        ["quick", "normal", "thorough"],
        [Mark(0.75, 0.6), Mark(0.9, 0.8)],
        load=lambda: load,
    )
    for load in (0.2, 0.8, 0.95, 0.85, 0.7, 0.5):
        choice = governor.choose("thorough")
        print(f"load {load:.2f}: {choice.level:<8} (lowered by {choice.reduced_by})")
    load = 0.99
    print(f"asked for on purpose: {governor.choose('thorough', explicit=True).level}")


if __name__ == "__main__":
    main()
