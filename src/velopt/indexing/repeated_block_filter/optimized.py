"""Find the lines that stand on most pages of one source, and keep them out of further work."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import blake2b

_NUMBER = re.compile(r"\d+")


@dataclass(frozen=True)
class FilteredPages:
    """The pages as they were, and which of their lines are furniture. Pages count from 0."""

    originals: tuple[str, ...]
    #: For each page the numbers of the lines that are left out, as ``splitlines`` counts them.
    removed: tuple[tuple[int, ...], ...]
    #: Each kind of line that is left out, as first seen, and on how many pages it stands.
    furniture: tuple[tuple[str, int], ...]

    def text(self, page: int) -> str:
        """The page without its furniture. ``originals[page]`` is the page with it."""
        left_out = self.removed[page]
        if not left_out:
            return self.originals[page]
        lines = self.originals[page].splitlines(keepends=True)
        for number in reversed(left_out):
            del lines[number]
        return "".join(lines)

    def texts(self) -> list[str]:
        """All pages without their furniture."""
        return [self.text(page) for page in range(len(self.originals))]


def _digests(page: str, number_lines: int) -> dict[int, bytes]:
    """Line number -> digest of the line, for the lines that are not blank."""
    lines = [
        (number, " ".join(line.split()))
        for number, line in enumerate(page.splitlines())
        if not line.isspace() and line
    ]
    found = {}
    for place, (number, line) in enumerate(lines):
        kind = b"exact"
        if place < number_lines or place >= len(lines) - number_lines:
            line, replaced = _NUMBER.subn("0", line)
            kind = b"numbered" if replaced else kind
        digest = blake2b(line.encode("utf-8", "surrogatepass"), digest_size=16, person=kind)
        found[number] = digest.digest()
    return found


def page_furniture(
    pages: Sequence[str],
    *,
    share: float = 0.6,
    min_pages: int = 4,
    number_lines: int = 2,
    keep_once: bool = False,
    keep_on: int | None = None,
) -> FilteredPages:
    """Mark the lines that stand on at least ``share`` of the pages of one source.

    A line must also stand on ``min_pages`` pages, so that a short source loses nothing by chance.
    Two lines are the same if they differ in spacing only. Among the first and last
    ``number_lines`` lines of a page that are not blank, all numbers count as equal as well, so
    that "Page 7 of 12" is recognised; elsewhere they do not, or the rows of a table of numbers
    would look alike. ``number_lines=0`` turns this off.

    A line that is repeated within a page counts once. Blank pages are not counted, and a page that
    consists of nothing else keeps its furniture: no page is left empty.

    With ``keep_once`` each line that is left out stays on one page, so that a search for it still
    finds something: on page ``keep_on`` if that page has the line, otherwise on the first page
    that has it. ``furniture`` lists these lines as well.

    The function keeps no state. ``ValueError`` for a share outside (0, 1], ``min_pages`` below 2,
    a negative ``number_lines``, or ``keep_on`` without ``keep_once`` or outside the pages.
    """
    if not 0 < share <= 1:
        raise ValueError("share must be above 0 and at most 1")
    if min_pages < 2:
        raise ValueError("min_pages must be at least 2")
    if number_lines < 0:
        raise ValueError("number_lines must not be negative")

    originals = tuple(pages)
    if keep_on is not None and (not keep_once or not 0 <= keep_on < len(originals)):
        raise ValueError("keep_on needs keep_once and must be the number of a page")
    digests = [_digests(page, number_lines) for page in originals]
    standing = Counter(digest for page in digests for digest in set(page.values()))
    written = sum(1 for page in digests if page)
    needed = max(min_pages, math.ceil(share * written - 1e-9))
    common = {digest for digest, count in standing.items() if count >= needed}

    removed: list[tuple[int, ...]] = []
    seen: dict[bytes, tuple[str, int]] = {}
    for text, page in zip(originals, digests, strict=True):
        left_out = tuple(number for number, digest in page.items() if digest in common)
        if len(left_out) == len(page):
            left_out = ()
        removed.append(left_out)
        if any(page[number] not in seen for number in left_out):
            lines = text.splitlines()
            for number in left_out:
                digest = page[number]
                seen.setdefault(digest, (lines[number].strip(), standing[digest]))
    if keep_once:
        home: dict[bytes, int] = {}  # digest -> the one page that keeps the line
        for number, page in enumerate(digests):
            for digest in page.values():
                if digest in common:
                    home.setdefault(digest, number)
        if keep_on is not None:
            home.update((digest, keep_on) for digest in digests[keep_on].values())
        removed = [
            tuple(line for line in left_out if home[digests[number][line]] != number)
            for number, left_out in enumerate(removed)
        ]
    return FilteredPages(originals, tuple(removed), tuple(seen.values()))
