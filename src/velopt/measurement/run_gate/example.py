"""Judge a run on this machine, and three made-up runs that went wrong."""

from __future__ import annotations

from dataclasses import replace

from velopt.measurement.run_gate import GateResult, MachineReading, RunConditions


def _show(title: str, result: GateResult | None) -> None:
    if result is None:
        return
    print(f"{title}: {'valid' if result.valid else 'INVALID'}")
    for line in result.reasons:
        print("  because", line)
    for line in result.unknown:
        print("  not checked:", line)


def main() -> None:
    with RunConditions(max_foreign_cpu=1.0, min_free_disk=0, files=[__file__]) as conditions:
        for _ in range(40):
            sum(range(200_000))
    _show("a run on this machine", conditions.result)

    gate = RunConditions()
    before = MachineReading(
        monotonic=0, wall=1000, own_cpu=5, all_cpu=900, cpus=4, free_disk=50 << 30, digest="a"
    )
    good = replace(before, monotonic=60, wall=1060, own_cpu=60, all_cpu=960)
    _show("a quiet minute", gate.judge(before, good))
    _show("a backup started", gate.judge(before, replace(good, all_cpu=1080)))
    _show("the code was edited", gate.judge(before, replace(good, digest="b")))
    _show("the laptop slept", gate.judge(before, replace(good, wall=4660, all_cpu=None)))


if __name__ == "__main__":
    main()
