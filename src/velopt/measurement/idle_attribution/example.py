"""A made-up server that uses a tenth of a processor although nobody asks it anything."""

from __future__ import annotations

from velopt.measurement.idle_attribution import PeriodicProbe, attribute_idle
from velopt.measurement.idle_attribution.baseline import idle_total
from velopt.measurement.idle_attribution.benchmark import Plan, System


def main() -> None:
    # Three processes; a health check every five seconds costs 0.3 s in the first one.
    plan = Plan(rates=(0.004, 0.021, 0.001), check_cost=0.3, check_every=5, uncounted=0.006)
    system = System(plan)
    used = idle_total(system.total, clock=lambda: system.now, sleep=system.sleep)
    print(f"the total says: {used:.3f} processor seconds a second, for no reason given\n")

    found = attribute_idle(
        system.read,
        system.total,
        probes={"health check": PeriodicProbe(system.check, every=5, owner="owner 0")},
        empty=system.refuse,
        clock=lambda: system.now,
        sleep=system.sleep,
    )
    for name, rate in sorted(found.owners.items(), key=lambda item: -item[1]):
        print(f"{name:12} {rate:.3f}")
        if name == "owner 0":
            print(f"  of which the health check {found.probes['health check']:.3f}")
            print(f"  of which anything else    {found.rest_of(name):.3f}")
    print(f"{'unexplained':12} {found.unexplained:.3f}")


if __name__ == "__main__":
    main()
