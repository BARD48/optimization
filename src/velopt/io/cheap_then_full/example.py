"""Fetch pages of two sites, one of which needs the expensive fetcher."""

from __future__ import annotations

from velopt.io.cheap_then_full import EscalatingFetcher


def main() -> None:
    log: list[str] = []

    def cheap(url: str) -> str:
        log.append("cheap")
        return "" if "app." in url else f"text of {url}"

    def full(url: str) -> str:
        log.append("full")
        return f"text of {url}"

    fetcher = EscalatingFetcher(cheap, full, lambda url, content: bool(content))
    for url in (
        "https://plain.example/1",
        "https://plain.example/2",
        "https://app.example/1",
        "https://app.example/2",
        "https://app.example/3",
        "https://plain.example/3",
    ):
        log.clear()
        result = fetcher.fetch(url)
        print(f"{url:26} used {' then '.join(log):16} complete: {result.complete}")


if __name__ == "__main__":
    main()
