"""A request that grows too large for its consumer on the way."""

from __future__ import annotations

from velopt.reliability.degrade_in_order import (
    Ladder,
    NothingLeft,
    RequestPart,
    notes_for_oldest,
    page_largest,
    stop_gathering,
)


def main() -> None:
    parts = [
        RequestPart("question", "Which contract ends first?", essential=True),
        RequestPart("search help", "how to search " * 20, gathering=True),
        RequestPart("contract 1", "ends in May. " * 30),
        RequestPart("contract 2", "ends in June. " * 200),
        RequestPart("contract 3", "ends in April. " * 30),
    ]
    ladder = Ladder([page_largest(300), stop_gathering(), notes_for_oldest(keep=1)])

    for capacity in (5000, 1500, 1000, 700, 20):
        descent = ladder.start(parts)
        try:
            while descent.size > capacity:  # the consumer refuses without giving a reason
                descent.refused()
            print(f"room for {capacity:>4}: sent {descent.size:>4}, steps: {descent.applied}")
        except NothingLeft as error:
            print(f"room for {capacity:>4}: {error}")
    print("what is left of the first contract:", descent.parts[1].text)


if __name__ == "__main__":
    main()
