"""Where does the time of a thousand calls go? Asked of twenty of them."""

from __future__ import annotations

import random

from velopt.measurement.sampled_phases import PhaseSampler


def main() -> None:
    now, reads = [0.0], [0]

    def clock() -> float:
        reads[0] += 1
        return now[0]

    truth = {"parse": 0.0, "query": 0.0, "render": 0.0}
    pick, sampler = random.Random(1), PhaseSampler(every=50, clock=clock)
    for _ in range(1000):
        with sampler.call("request"):
            for name, usual in (("parse", 0.002), ("query", 0.010), ("render", 0.004)):
                with sampler.phase(name):
                    seconds = usual * pick.uniform(0.5, 1.5)
                    now[0] += seconds
                    truth[name] += seconds
            now[0] += 0.001
    report = sampler.report()["request"]
    print(f"{report.calls} calls, {report.total:.2f} s (simulated), {report.sampled} in detail")
    print("phase     share   estimated   true")
    for name, phase in report.phases.items():
        print(
            f"{name:<8} {phase.share:>6.0%} {phase.estimated_total:>9.2f} s {truth[name]:>5.2f} s"
        )
    print(f"outside  {report.unexplained:>6.0%}")
    print(f"the clock was read {reads[0]:,} times; timing everything takes {8 * 1000:,}")


if __name__ == "__main__":
    main()
