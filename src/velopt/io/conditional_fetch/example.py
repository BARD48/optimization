"""Visit a page three times; it changes before the last visit."""

from __future__ import annotations

from velopt.bench.servers import LocalServer, Reply, Request, ask
from velopt.io.conditional_fetch import ConditionalFetcher


def main() -> None:
    page = {"tag": '"v1"', "body": b"first text " * 1000}

    def answer(request: Request) -> Reply:
        if request.headers.get("If-None-Match") == page["tag"]:
            return Reply(status=304)
        return Reply(page["body"], headers={"ETag": str(page["tag"])})  # type: ignore[arg-type]

    with LocalServer(answer) as server:
        fetcher = ConditionalFetcher(lambda url, headers: ask(url, headers=headers))
        for visit in ("first visit", "again", "after a change"):
            if visit == "after a change":
                page = {"tag": '"v2"', "body": b"second text " * 1000}
            fetched = fetcher.fetch(server.url("/page"))
            print(
                f"{visit:15} {len(fetched.body):,} bytes of content, changed: {fetched.changed},"
                f" received {fetched.received:,} bytes"
            )


if __name__ == "__main__":
    main()
