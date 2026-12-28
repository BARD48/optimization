"""Three changes of a list of rows, of which the fingerprint sees one."""

from __future__ import annotations

from experiments.caching.count_fingerprint import FingerprintedValue, fingerprint_of


def main() -> None:
    rows = {"a": (10, "first"), "b": (20, "second")}  # name -> time of change, text

    value = FingerprintedValue(
        lambda: fingerprint_of(moment for moment, _ in rows.values()),
        lambda: (
            fingerprint_of(moment for moment, _ in rows.values()),
            sorted(text for _, text in rows.values()),
        ),
    )

    def show(change: str) -> None:
        truth = sorted(text for _, text in rows.values())
        seen = value.get()
        print(f"{change:<44}{'seen' if seen == truth else f'MISSED, still {seen}'}")

    show("at the start")
    rows["a"] = (30, "edited")
    show("a row is edited")
    del rows["b"]
    rows["c"] = (25, "third")
    show("one row deleted, an older one restored")
    rows["c"] = (29, "late")
    show("an earlier writer's change becomes visible")
    print("use velopt.caching.StampedValue instead")


if __name__ == "__main__":
    main()
