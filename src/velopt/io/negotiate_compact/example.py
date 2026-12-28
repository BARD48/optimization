"""The same vectors from a server that knows the compact form, and from one that does not."""

from __future__ import annotations

from dataclasses import replace
from functools import partial

from velopt.bench.servers import Answer, LocalServer, ask
from velopt.io.negotiate_compact import fetch_compact
from velopt.io.negotiate_compact.benchmark import forms, make_producer


def _ask_for(url: str, accept: str) -> Answer:
    return ask(url, headers={"Accept": accept})


def main() -> None:
    knows = make_producer(count=50, dims=64)
    values = []
    for title, producer in (
        ("knows the compact form", knows),
        ("ignores the wish", replace(knows, knows_compact=False)),
        ("cuts it short", replace(knows, compact=knows.compact[:-4])),
    ):
        with LocalServer(producer.answer) as server:
            url = server.url()
            answer = fetch_compact(partial(_ask_for, url), *forms(50, 64))
        values.append(answer.value)
        print(
            f"{title:23} compact: {answer.compact!s:5} received {answer.received:>7,} bytes"
            f" in {answer.requests} request(s)"
        )
    print("same vectors each time:", values[0] == values[1] == values[2])


if __name__ == "__main__":
    main()
