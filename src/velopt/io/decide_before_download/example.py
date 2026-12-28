"""Pick the small PDF files from a list of links."""

from __future__ import annotations

from velopt.io.decide_before_download import Candidate, Selector


def main() -> None:
    contents = {
        "/report.pdf": b"%PDF- the report",
        "/film.mp4": bytes(5_000_000),
        "/atlas.pdf": b"%PDF-" + bytes(9_000_000),
        "/download?id=7": b"%PDF- without a name",
        "/broken.pdf": b"<html>please log in</html>",
    }
    candidates = [
        Candidate("https://example.org/report.pdf"),
        Candidate("https://example.org/film.mp4"),
        Candidate("https://example.org/atlas.pdf", size=9_000_005),
        Candidate("https://example.org/download?id=7", type="application/octet-stream"),
        Candidate("https://example.org/broken.pdf"),
    ]
    received = []

    def get(url: str) -> tuple[str | None, bytes]:
        body = contents[url.removeprefix("https://example.org")]
        received.append(len(body))
        return None, body

    selector = Selector(
        ["application/pdf"], max_bytes=1_000_000, check=lambda body: body.startswith(b"%PDF-")
    )
    for candidate in candidates:
        print(f"{candidate.url:36} ruled out before: {selector.refuses(candidate)}")
    accepted = [candidate.url for candidate, _ in selector.select(candidates, get)]
    print(f"accepted: {accepted}")
    print(f"received {sum(received):,} of {sum(map(len, contents.values())):,} bytes")


if __name__ == "__main__":
    main()
