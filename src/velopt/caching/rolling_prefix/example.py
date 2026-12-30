"""A conversation that grows, is prepared in the background, and is edited."""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor

from velopt.caching.rolling_prefix import PrefixSummary


def main() -> None:
    batches: list[int] = []

    def longest(messages: Sequence[str]) -> str:
        batches.append(len(messages))
        return max(messages, key=len, default="")

    summary = PrefixSummary(longest, lambda a, b: a if len(a) >= len(b) else b, encode=str.encode)
    talk = [f"message {'x' * (number % 7)}" for number in range(100)]
    summary.of(talk)
    talk.append("one more message, a long one")
    print(f"after a new message: {summary.of(talk)!r}, processed {batches}")

    batches.clear()
    talk.append("ok")
    with ThreadPoolExecutor(1) as executor:
        summary.prepare(talk, executor).result()
        prepared = list(batches)
        summary.of(talk)
    print(f"prepared in the background: {prepared}, then on request: {batches[len(prepared) :]}")

    batches.clear()
    talk[50] = "edited"
    summary.of(talk)
    print(f"after an edit in the middle all of it is processed again: {batches}")


if __name__ == "__main__":
    main()
