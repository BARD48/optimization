"""A calendar that shows the same three pages for ever, next to a catalogue of different items."""

from __future__ import annotations

from velopt.concurrency.distinct_yield import DistinctYield


def fetch(address: str) -> bytes:
    number = int(address.rsplit("/", 1)[1])
    return f"calendar {number % 3}".encode() if "calendar" in address else address.encode()


def main() -> None:
    gate = DistinctYield(window=20, min_samples=40, probe_every=100)
    fetched = {"calendar": 0, "item": 0}
    for number in range(500):
        for family in fetched:
            verdict = gate.admit(f"https://example.org/{family}/{number}")
            if verdict.allowed:
                fetched[family] += 1
                gate.record(verdict, fetch(f"/{family}/{number}"))
    print("fetched", fetched)
    print("closed:", gate.closed())


if __name__ == "__main__":
    main()
