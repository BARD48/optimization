"""Two pages share a price. When it changes, both go, and the third page stays."""

from __future__ import annotations

from velopt.caching.reverse_dependencies import DependentsIndex, SourceLog


def main() -> None:
    parts = {"price": "12", "title": "Pump", "address": "Main Street"}
    pages = {"product": ["title", "price"], "basket": ["price"], "contact": ["address"]}
    cache: DependentsIndex[str] = DependentsIndex()

    def show(page: str) -> None:
        made = []

        def compute(log: SourceLog) -> str:
            made.append(page)
            for part in pages[page]:
                log.on(part)
            return ", ".join(parts[part] for part in pages[page])

        text = cache.get(page, compute)
        print(f"  {page:8} {text:14} {'made' if made else 'from the cache'}")

    for page in pages:
        show(page)
    parts["price"] = "14"
    print(f"the price changes: {cache.changed('price')} pages dropped")
    for page in pages:
        show(page)
    print(cache.stats())


if __name__ == "__main__":
    main()
