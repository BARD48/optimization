"""A day with a budget of 100 units, a bulk job at night and users during the day."""

from __future__ import annotations

from datetime import UTC, datetime, time

from velopt.reliability.budget_shares import SharedBudget, ShareSpent


def main() -> None:
    now = datetime(2030, 5, 6, 2, 0, tzinfo=UTC)
    with SharedBudget(
        ":memory:",
        total=100,
        shares={"users": 70, "bulk": 20},  # 10 are left as the reserve
        release_at=time(20),
        clock=lambda: now,
    ) as budget:

        def use(kind: str, wanted: int, *, final: bool = False) -> None:
            granted = 0
            try:
                for _ in range(wanted):
                    budget.spend(kind, final=final)
                    granted += 1
            except ShareSpent as error:
                print(f"{now:%H:%M}  {kind}: {granted} of {wanted} ({error.left} left)")
            else:
                print(f"{now:%H:%M}  {kind}: all {wanted}")

        use("bulk", 500)
        now = now.replace(hour=11)
        use("users", 60)
        now = now.replace(hour=21)
        print(f"{now:%H:%M}  unused shares are released")
        use("bulk", 500)
        use("users", 1)
        use("users", 3, final=True)
        print("spent today:", budget.spent_today())


if __name__ == "__main__":
    main()
