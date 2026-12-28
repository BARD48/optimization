"""Two sources tell the same story in different words. The first one breaks, early or late."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from velopt.reliability.first_byte_fallback import stream_with_fallback
from velopt.reliability.first_byte_fallback.baseline import stream_with_retry


def _source(text: str, breaks_after: int | None = None) -> Callable[[], Iterator[str]]:
    def read() -> Iterator[str]:
        for number, word in enumerate(text.split()):
            if number == breaks_after:
                raise ConnectionResetError("source broke off")
            yield word

    return read


def main() -> None:
    first, second = "The total is 40 euros in all.", "All in all: 40 euros."
    for title, breaks_after in (("breaks before the first word", 0), ("breaks after 4 words", 4)):
        print(title)
        sources = [_source(first, breaks_after), _source(second)]
        print("  retry anywhere:", " ".join(stream_with_retry(sources)))
        with stream_with_fallback(sources) as stream:
            text = " ".join(stream)
        end = "" if stream.complete else f" [incomplete: {stream.error}]"
        print(f"  first item rule: {text}{end}")


if __name__ == "__main__":
    main()
