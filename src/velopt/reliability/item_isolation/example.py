"""Orders to send, two of them broken; then a mail server that is down for all."""

from __future__ import annotations

from velopt.reliability.item_isolation import baseline, sweep


def main() -> None:
    orders = [{"id": number, "amount": number * 10} for number in range(1, 9)]
    del orders[2]["amount"]
    orders[5]["amount"] = "sixty"  # type: ignore[assignment]
    sent: list[int] = []

    def send(order: dict[str, int]) -> None:
        order["amount"] + 1  # raises for a broken order
        sent.append(order["id"])

    try:
        baseline.sweep(orders, send)
    except KeyError as error:
        print(f"plain loop: ended by {error!r}, sent {sent}")
    sent.clear()
    report = sweep(orders, send, describe=lambda order: f"order {order['id']}")
    print(f"guarded:    sent {sent}, {report.failed} failed")
    for failure in report.failures:
        print(f"  {failure.item}: {failure.kind}: {failure.message}")

    def unreachable(order: dict[str, int]) -> None:
        raise ConnectionRefusedError("mail server")

    report = sweep(range(1000), unreachable, max_in_a_row=5)  # type: ignore[arg-type]
    print(f"server down: stopped={report.stopped} after {report.failed} of 1000 items")


if __name__ == "__main__":
    main()
