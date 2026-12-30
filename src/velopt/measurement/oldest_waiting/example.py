"""Two queues: a long one that moves, and a short one that does not."""

from __future__ import annotations

from velopt.measurement.oldest_waiting import OldestWaiting


def main() -> None:
    now = [0.0]
    busy = OldestWaiting[int](clock=lambda: now[0])
    stuck = OldestWaiting[str](clock=lambda: now[0])
    stuck.add("report 17")
    for number in range(60):
        busy.add(number)
    print("minute   busy: length, oldest    stuck: length, oldest")
    for minute in range(1, 5):
        for number in range(60 * minute, 60 * minute + 60):
            now[0] += 1.0
            busy.add(number)
            busy.remove(number - 60)
        print(
            f"{minute:>6}   {len(busy):>12}, {busy.age() or 0:>4.0f} s"
            f"   {len(stuck):>14}, {stuck.age() or 0:>4.0f} s"
        )
    print(f"the one to look at: {stuck.oldest()}")
    stuck.remove("report 17")
    print(f"an empty queue has no age: {stuck.age()}")


if __name__ == "__main__":
    main()
