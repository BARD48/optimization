"""The same burst with a pool for the whole machine and with one for a small container."""

from __future__ import annotations

from experiments.concurrency.visible_cpu_override import override_visible_cpus, processor_quota
from experiments.concurrency.visible_cpu_override.benchmark import serve_burst


def main() -> None:
    quota = processor_quota()
    print(f"quota of this container: {'none' if quota is None else quota}")
    environment = override_visible_cpus(2, {"PATH": "/usr/bin", "GOMAXPROCS": "4"})
    print("a child would get:", {name: environment[name] for name in sorted(environment)})
    for name, variables in (("64 processors", {}), ("2 processors", environment)):
        burst = serve_burst(60, variables)
        print(
            f"believes in {name:<13} at most {burst.threads:>2} threads, "
            f"up to {burst.peak_waiting:>2} of 60 requests wait for one"
        )


if __name__ == "__main__":
    main()
