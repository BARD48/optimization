"""A call that returns at once and pays later, measured on this machine."""

from __future__ import annotations

import threading

from velopt.measurement.deferred_work_window import settled_cost
from velopt.measurement.deferred_work_window.baseline import cost_of_call


def main() -> None:
    written = 0

    def flush() -> None:
        nonlocal written
        written += 9_000

    def save() -> None:
        """Writes a little now, and the rest when a timer fires."""
        nonlocal written
        written += 1_000
        timer = threading.Timer(delay, flush)
        timer.daemon = True
        timer.start()

    delay = 0.1
    print(f"until the call returns: {cost_of_call(save, lambda: written)[1]:,} bytes")
    threading.Event().wait(0.2)

    result = settled_cost(save, lambda: written, window=0.4)
    print(f"until it settles:       {result.cost:,.0f} bytes, {result.later:,.0f} of them later")
    print("  per slice:", [int(used) for used in result.slices])

    short = settled_cost(save, lambda: written, window=0.11, slices=5)
    print(f"with a short window:    {short.cost}; {short.reason}")


if __name__ == "__main__":
    main()
