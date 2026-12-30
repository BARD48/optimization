"""A simulated service: where does its time go, and does it queue or share when busy?"""

from __future__ import annotations

from velopt.measurement.probe_ladder.benchmark import FakeService, climb


def main() -> None:
    for name, service in (
        ("two slots", FakeService(slots=2)),
        ("a shared output rate", FakeService(streams=1)),
    ):
        report = climb(service, rounds=5, parallel=(4,))
        print(f"{name}: {report.calls} calls")
        for step in report.steps:
            print(f"  {step}")
        level = report.levels[-1]
        print(f"  four at once: queued {level.queued}, shared {level.shared}")


if __name__ == "__main__":
    main()
