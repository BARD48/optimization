"""Ask four simulated services for their limits. A minute passes in no time."""

from __future__ import annotations

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.limit_probe import ProbeNotAllowed, baseline
from velopt.measurement.limit_probe.benchmark import TARGET, FakeService, probe
from velopt.measurement.limit_probe.optimized import probe_limits


def main() -> None:
    services = {
        "3 at once": lambda: FakeService(parallel=3),
        "20 a minute": lambda: FakeService(per_window=20),
        "20 a minute for each key": lambda: FakeService(per_window=20, per_key=True),
        "20 a minute, wait stated wrongly": lambda: FakeService(per_window=20, states=0.5),
    }
    for name, make in services.items():
        service = make()
        guess = run_virtual(baseline.guess_limit(service, TARGET))
        report = probe(make(), keys=("first", "second"))
        print(f"a service that allows {name}")
        print(f"  guess: {guess} at once")
        print(
            f"  probe: {report.kind} limit {report.limit}, scope: {report.scope}, "
            f"stated wait: {report.wait or 'none'}, {report.calls} calls"
        )
    try:
        run_virtual(probe_limits(FakeService(), "https://api.example.test/"))
    except ProbeNotAllowed as refusal:
        print(refusal)


if __name__ == "__main__":
    main()
