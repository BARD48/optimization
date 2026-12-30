"""An offer begins and ends, and the cached list of offers follows."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from velopt.caching.due_transitions import Transition, TransitionClock


def main() -> None:
    now = datetime(2030, 5, 1, 8, 0, tzinfo=UTC)
    offers = {
        "spring": (now + timedelta(hours=1), now + timedelta(hours=3)),
        "tea": (now + timedelta(hours=1), None),
    }
    version, cached = 1, {}

    def valid_now() -> list[str]:
        if version not in cached:
            print("  (list made again)")
            cached[version] = [
                name
                for name, (begin, end) in offers.items()
                if begin <= now and (not end or now < end)
            ]
        return cached[version]

    def on_due(due: list[Transition[str]], position: float) -> None:
        nonlocal version
        version += 1
        print(f"  {len(due)} date(s) reached: {', '.join(one.item for one in due)}")

    clock = TransitionClock(on_due, clock=lambda: now.timestamp())
    for name, dates in offers.items():
        clock.schedule(name, [date.timestamp() if date else None for date in dates])
    for _ in range(5):
        print(f"{now:%H:%M}")
        clock.tick()
        print(f"  offers: {', '.join(valid_now()) or 'none'}")
        now += timedelta(minutes=45)


if __name__ == "__main__":
    main()
