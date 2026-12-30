"""Three services whose pools all look small, and a server that allows a hundred."""

from __future__ import annotations

from velopt.database.connection_budget import Budget, Use, check_budget
from velopt.database.connection_budget.baseline import check_each_pool


def main() -> None:
    uses = [
        Use("web", ceiling=10, processes=4, replicas=2, single=1, role="app"),
        Use("worker", ceiling=5, processes=2, replicas=3, single=1, role="app"),
        Use("reports", ceiling=4, role="reader"),
    ]
    budget = Budget(server=100, reserved=5, roles={"app": 80, "reader": 10})
    print("pools of 10, 5 and 4 connections; the server allows 100")
    print(f"each pool by itself: {len(check_each_pool(uses, budget))} findings")
    findings = check_budget(uses, budget)
    print(f"the whole budget:    {len(findings)} findings")
    for finding in findings:
        print(f"  {finding}")
    smaller = [
        Use("web", ceiling=6, processes=4, replicas=2, single=1, role="app"),
        Use("worker", ceiling=3, processes=2, replicas=3, single=1, role="app"),
        Use("reports", ceiling=4, role="reader"),
    ]
    print(f"after shrinking two pools: {check_budget(smaller, budget) or 'fits'}")


if __name__ == "__main__":
    main()
