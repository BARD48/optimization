"""One user floods; what does the next one get?"""

from __future__ import annotations

from velopt.concurrency.layered_limits import LimitChain, LimitLayer, baseline


def main() -> None:
    layers = [LimitLayer("user", rate=1, burst=3), LimitLayer("all", rate=10, burst=20)]
    for name, kind in (("widest first", baseline.WidestFirst), ("narrowest first", LimitChain)):
        limits = kind(layers, clock=lambda: 0.0)
        flood = [limits.charge({"user": "loud"}) for _ in range(100)]
        quiet = limits.charge({"user": "quiet"})
        print(f"{name}: {sum(d.allowed for d in flood)} of 100 calls of the loud user pass")
        print(f"    its last call was refused by the limit {flood[-1].refused_by!r}")
        answer = "passes" if quiet.allowed else f"is refused by the limit {quiet.refused_by!r}"
        print(f"    the first call of a quiet user {answer}")


if __name__ == "__main__":
    main()
