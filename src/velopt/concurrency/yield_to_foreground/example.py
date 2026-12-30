"""Watch the number of background slots while live calls come and go."""

from __future__ import annotations

from velopt.concurrency.yield_to_foreground import ForegroundAware


def main() -> None:
    now, strained = 0.0, None
    limits = ForegroundAware(
        8, floor=1, busy=10, window=10, settle=5, pressure=lambda: strained, clock=lambda: now
    )
    print(f"nobody is there:                      {limits.allowance()} background slots")
    for calls in (3, 7):
        for _ in range(calls):
            with limits.foreground():
                now += 0.1
        print(f"{calls} more live calls:                    {limits.allowance()}")
    now += 12
    print(f"12 seconds later, all is quiet:       {limits.allowance()}")
    now += 1
    strained = 0.5
    print(f"the machine is strained by others:    {limits.allowance()}")
    strained = None
    now += 1
    print(f"a second after the last sign of that: {limits.allowance()}")
    now += 5
    print(f"five seconds later:                   {limits.allowance()}")


if __name__ == "__main__":
    main()
