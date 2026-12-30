"""Read a small shop whose links carry a tracking parameter."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from velopt.io.duplicate_addresses import PatternWatch, fetch_distinct


def shop(url: str) -> bytes:
    """A server that uses ``size`` and ignores ``ref``."""
    parts = urlsplit(url)
    size = parse_qs(parts.query).get("size", ["all"])[0]
    return f"{parts.path} in size {size}".encode()


def main() -> None:
    urls = [
        f"http://shop.example/item/{item}?size={size}&ref={ref}"
        for item in range(20)
        for size in ("s", "m")
        for ref in ("mail", "news", "home")
    ]
    fetched: list[str] = []

    def fetch(url: str) -> bytes:
        fetched.append(url)
        return shop(url)

    watch = PatternWatch()
    contents = fetch_distinct(urls, fetch, watch)
    right = all(contents[url] == shop(url) for url in urls)
    print(f"{len(urls)} addresses with {len(set(contents.values()))} different contents")
    print(f"{len(fetched)} fetched, every content right: {right}")
    print(f"left out for items: {sorted(watch.idle_parameters(urls[0]))}")


if __name__ == "__main__":
    main()
