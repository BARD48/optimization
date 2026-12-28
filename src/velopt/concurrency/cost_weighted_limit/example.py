"""Cheap reads leave room for the exports, and unknown operations pay the highest price."""

from __future__ import annotations

from velopt.concurrency.cost_weighted_limit import WeightedAllowance


def main() -> None:
    now = [0.0]
    allowance = WeightedAllowance(
        {"read": 1, "export": 10},
        capacity=30,
        period=60,
        reserved={"read": 10},
        clock=lambda: now[0],
    )
    for kind in ("export", "export", "export", "read", "unheard-of"):
        charge = allowance.charge("client", kind)
        wait = "" if charge.allowed else f", try again in {charge.retry_after:.0f} s"
        print(f"{kind:<10} {charge.units:>2.0f} units: {'ok' if charge.allowed else 'no'}{wait}")


if __name__ == "__main__":
    main()
