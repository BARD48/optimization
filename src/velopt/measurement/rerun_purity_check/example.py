"""A text cleaner that remembers lines it has seen, as a header remover might."""

from __future__ import annotations

from velopt.measurement.rerun_purity_check import check_rerun

PAGES = ["Annual report\nsales grew", "Annual report\ncosts fell", "Appendix\ntables"]


class Cleaner:
    """Drops lines it has met before. The memory lives as long as the object."""

    def __init__(self) -> None:
        self.seen: set[str] = set()

    def __call__(self, page: str) -> str:
        kept = [line for line in page.splitlines() if line not in self.seen]
        self.seen.update(kept)
        return "\n".join(kept)


def clean_without_memory(page: str) -> str:
    return "\n".join(dict.fromkeys(page.splitlines()))


def main() -> None:
    print("with memory:   ", check_rerun(Cleaner(), PAGES))
    print("without memory:", check_rerun(clean_without_memory, PAGES))


if __name__ == "__main__":
    main()
