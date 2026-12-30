"""Prices kept as text under "price:7" move to numbers under ("price", 7, "EUR")."""

from __future__ import annotations

from velopt.caching.old_layout_read_through import LayoutMigration

Key = tuple[str, int, str]


def old_key(key: Key) -> str:
    return f"{key[0]}:{key[1]}"


def convert(key: Key, entry: str) -> float | None:
    amount, currency = entry.split()
    # The old key did not hold the currency, so the entry has to say whether it is the right one.
    return float(amount) if currency == key[2] else None


def main() -> None:
    old = {"price:1": "9.50 EUR", "price:2": "12.00 USD", "price:3": "damaged", "price:4": "1 EUR"}
    cache: LayoutMigration[Key, str, float]
    cache = LayoutMigration({}, old, old_key=old_key, convert=convert, budget=4, weigh=lambda _: 1)
    print(f"start: {cache.weight} entries in both places")
    for number in (1, 2, 3, 1):
        print(f"  price {number} in EUR: {cache.get(('price', number, 'EUR'))}")
    cache.set(("price", 2, "EUR"), 11.0)
    print(f"now: {cache.weight} entries, left in the old place: {old}")
    print(cache.stats())


if __name__ == "__main__":
    main()
