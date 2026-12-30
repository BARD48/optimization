"""Queue messages for a worker that reads two of their fields."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from velopt.memory._held import held_bytes
from velopt.memory.thin_work_items import UndeclaredField, thin
from velopt.memory.thin_work_items.baseline import whole


def messages() -> Iterator[dict[str, Any]]:
    for number in range(100):
        yield {
            "id": number,
            "subject": f"message {number}",
            "body": bytes(20_000),
            "headers": {f"x-{n}": "value" * n for n in range(20)},
        }


def work(message: Any) -> str:
    return f"{message['id']}:{message['subject'].upper()}"


def main() -> None:
    full = whole(messages())
    small = thin(messages(), fields=("id", "subject"))
    print(f"queue of whole messages: {held_bytes(full):>9,} bytes")
    print(f"queue of thin items:     {held_bytes(small):>9,} bytes")
    print("same results:", [work(item) for _, item in full] == [work(item) for item in small])
    print("one item:", small[7], "from position", small[7].position)
    try:
        len(small[7]["body"])
    except UndeclaredField as error:
        print("refused:", error)


if __name__ == "__main__":
    main()
