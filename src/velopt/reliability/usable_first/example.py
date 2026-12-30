"""An item can be read at once; one enrichment fails, and one comes too late."""

from __future__ import annotations

from velopt.reliability.usable_first import StagedItem, StagedItems, run_stages


def _show(items: StagedItems) -> None:
    item = items.get("report")
    assert item is not None
    print(f"  {item.value!r} extras={item.extras} waiting={item.waiting} failed={item.failed}")


def main() -> None:
    def summary(item: StagedItem) -> str:
        return item.value[:12] + "..."

    def translation(item: StagedItem) -> str:
        raise ConnectionError("translator is down")

    with StagedItems(max_attempts=2) as items:
        first = items.publish("report", "a long text about storage", ["summary", "translation"])
        print("published, and readable from now on:")
        _show(items)
        stages = {"summary": summary, "translation": translation}
        for number in (1, 2):
            print(f"run {number}: {run_stages(items, stages)}")
            _show(items)
        print("a new version replaces the text:")
        items.publish("report", "a better text", ["summary"])
        print(f"  summary of the old text accepted: {items.attach(first, 'summary', 'old')}")
        print(f"  {run_stages(items, {'summary': summary})}")
        _show(items)


if __name__ == "__main__":
    main()
