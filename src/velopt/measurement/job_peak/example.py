"""A large job, then a small one, measured in one process both ways."""

from __future__ import annotations

from functools import partial

from velopt.measurement.job_peak import JobPeak, baseline
from velopt.measurement.job_peak.benchmark import MIB, SimulatedProcess


def _text(value: int | None) -> str:
    return "unknown" if value is None else f"{value / MIB:,.0f} MiB"


def _highest(process: SimulatedProcess) -> int:
    return process.highest


def main() -> None:
    print("a simulated process that holds 40 MiB when idle")
    for name, can_reset in (("the mark can be reset", True), ("it cannot be reset", False)):
        first, second = SimulatedProcess(), SimulatedProcess(can_reset=can_reset)
        print(name)
        for job in (800, 10):
            with baseline.JobPeak(partial(_highest, first)) as usual:
                first.run([job * MIB])
            with JobPeak(second) as own:
                second.run([job * MIB])
            print(
                f"  a job of {job:>3} MiB: process maximum {_text(usual.peak):>7}, "
                f"its own peak {_text(own.peak):>7}, at most {_text(own.at_most):>7}"
            )
    with JobPeak() as real:
        block = b"x" * (64 * MIB)
    print(f"this process while it held {len(block) // MIB} MiB: {_text(real.peak)}", end=", ")
    print(f"at most {_text(real.at_most)}")


if __name__ == "__main__":
    main()
