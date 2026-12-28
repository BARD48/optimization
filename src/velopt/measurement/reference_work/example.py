"""Runs on a simulated machine that gets slower, and one on this machine."""

from __future__ import annotations

from velopt.measurement.reference_work import ReferenceWork, comparable
from velopt.measurement.reference_work.benchmark import Machine


def main() -> None:
    machine = Machine()
    reference = ReferenceWork(work=lambda: machine.do(1.0), clock=machine.clock)

    def job(speed_after: float) -> None:
        machine.do(50)
        machine.speed = speed_after
        machine.do(50)

    print("the same job on a simulated machine; reference work before and after")
    records = [
        ("steady", reference.run(lambda: job(1.0))),
        ("slows down", reference.run(lambda: job(0.7))),
        ("stays slow", reference.run(lambda: job(0.7))),
    ]
    for name, record in records:
        verdict = "valid" if record.valid else f"invalid, drift {record.drift:.0%}"
        same = "comparable" if comparable(records[0][1], record) else "not comparable"
        print(f"  {name:11} {record.seconds:6.1f} s  {verdict:22} {same} with the first")

    real = ReferenceWork().run(lambda: sum(range(200_000)))
    print("\non this machine")
    print(f"  the run took {real.relative:.2f} times the reference work, version {real.version}")
    print(f"  drift {real.drift:.1%}, so it is {'valid' if real.valid else 'to be repeated'}")


if __name__ == "__main__":
    main()
