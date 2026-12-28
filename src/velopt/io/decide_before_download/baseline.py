"""The usual way: fetch every link, then keep what fits."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator

from velopt.io.decide_before_download.optimized import Candidate, Selector


def select_after(
    selector: Selector,
    candidates: Iterable[Candidate],
    get: Callable[[str], tuple[str | None, bytes]],
) -> Iterator[tuple[Candidate, bytes]]:
    """Use only the final check of the same selector."""
    for candidate in candidates:
        declared, body = get(candidate.url)
        if selector.accepts(candidate, declared, body):
            yield candidate, body
