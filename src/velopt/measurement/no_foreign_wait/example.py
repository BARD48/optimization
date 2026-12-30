"""A module as it could be in any service, and what a check says about it."""

from __future__ import annotations

from velopt.measurement.no_foreign_wait import find_waits_in_transactions
from velopt.measurement.no_foreign_wait.baseline import grep_waits

SOURCE = """\
from tools import notify

async def pay(pool, bank, order):
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("UPDATE orders SET state = 'paying'")
        receipt = await bank.charge(order)
        async with pool.acquire() as second:
            await second.execute("INSERT INTO receipts VALUES (1)")
        await conn.execute("UPDATE orders SET state = 'paid'")
    await notify(order)
"""


def main() -> None:
    for number, line in enumerate(SOURCE.splitlines(), 1):
        print(f"{number:3} {line}")
    print("\na text search for slow calls finds lines:", grep_waits(SOURCE))
    print("the syntax tree finds:")
    for wait in find_waits_in_transactions(SOURCE, "pay.py"):
        print("  ", wait)


if __name__ == "__main__":
    main()
