"""A call that computes and a call that waits take the same time, and are told apart."""

from __future__ import annotations

from velopt.measurement.cpu_and_wall import baseline, cpu_clock_step, loops_for, measure
from velopt.measurement.cpu_and_wall.benchmark import spin, wait


def main() -> None:
    step = cpu_clock_step()
    print(f"the CPU clock of this system moves in steps of {step * 1000:.4f} ms")
    loops = loops_for(lambda: spin(0.012), max(0.05, 21 * step))
    for name, function in (
        ("computing 12 ms", lambda: spin(0.012)),
        ("waiting 12 ms", lambda: wait(0.012)),
    ):
        once = baseline.measure(function)
        timing = measure(function, loops=loops, step=step)
        busy = "unknown" if timing.busy is None else f"{timing.busy:.0%}"
        print(f"{name}: one look at the clock says {once * 1000:.1f} ms")
        print(f"  {loops} loops: wall {timing.wall * 1000:.1f} ms a call, busy {busy}")


if __name__ == "__main__":
    main()
