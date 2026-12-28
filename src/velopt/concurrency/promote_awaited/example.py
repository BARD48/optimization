"""A thousand previews are being made when somebody opens page 900."""

from __future__ import annotations

from velopt.concurrency.promote_awaited import PromotingQueue
from velopt.concurrency.promote_awaited.baseline import UniqueQueue


def place_of_the_opened_page(
    queue: PromotingQueue[int, str] | UniqueQueue[int, str],
) -> tuple[int, int]:
    """After how many further previews page 900 is there, and how many were made altogether."""
    for page in range(1000):
        queue.add(page, f"preview of page {page}")
    order = []
    while len(queue):
        page, _ = queue.pop()
        queue.done(page)
        order.append(page)
        if len(order) == 100:
            print(f"  opening page 900: the queue says {queue.add(900, '', awaited=True)!r}")
    return order.index(900) - 99, len(order)


def main() -> None:
    queues: list[tuple[str, PromotingQueue[int, str] | UniqueQueue[int, str]]] = [
        ("a second request is ignored", UniqueQueue()),
        ("a second request promotes", PromotingQueue()),
    ]
    for name, queue in queues:
        print(f"{name}:")
        waited, made = place_of_the_opened_page(queue)
        print(f"  ready after {waited} more previews, {made} made in all")


if __name__ == "__main__":
    main()
