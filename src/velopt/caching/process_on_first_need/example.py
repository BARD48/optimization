"""Three files are found; only the one that is asked for gets processed."""

from __future__ import annotations

from collections.abc import Hashable

from velopt.caching.process_on_first_need import OnNeed


def _read(item: Hashable, title: str) -> str:
    return f"full text of {title}"


def main() -> None:
    store = OnNeed(_read)
    for number, title in enumerate(["plan", "minutes", "budget"]):
        store.discover(number, title)
    print(store.get([1], max_wait=1.0)[0].result)
    for view in store.listing():
        print(f"{view.description:<8} {view.state.value}")
    store.close()


if __name__ == "__main__":
    main()
