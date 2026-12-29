"""The number of ``difflib.SequenceMatcher``, computed with the runtime's substring search.

The matcher's ratio is defined by the longest common contiguous block of two texts, then the
longest blocks to its left and to its right, and so on. The matcher finds each block by going
through all pairs of equal characters, in Python. For long texts that are mostly equal those pairs
are very many. ``str.find`` and ``str.startswith`` do the same comparing in compiled code and on
whole pieces, so the block can be found by asking a sharper question: does a block longer than the
best one so far exist?
"""

from __future__ import annotations

from difflib import Match

#: From this length of the best block on, positions are ruled out several at a time.
_BATCH_FROM = 32


def _ahead(a: str, i: int, b: str, j: int, limit: int) -> int:
    """How many of the next ``limit`` characters from ``a[i]`` and ``b[j]`` are equal."""
    same, step = 0, 1
    while same < limit:
        step = min(step, limit - same)
        if b.startswith(a[i + same : i + same + step], j + same):
            same += step
            step *= 2
        elif step == 1:
            break
        else:
            limit, step = same + step - 1, step // 2
    return same


def _behind(a: str, i: int, b: str, j: int, limit: int) -> int:
    """How many of the ``limit`` characters before ``a[i]`` and ``b[j]`` are equal."""
    same, step = 0, 1
    while same < limit:
        step = min(step, limit - same)
        if b.startswith(a[i - same - step : i - same], j - same - step):
            same += step
            step *= 2
        elif step == 1:
            break
        else:
            limit, step = same + step - 1, step // 2
    return same


def _longest(a: str, b: str, alo: int, ahi: int, blo: int, bhi: int) -> tuple[int, int, int]:
    """The longest common block of the two regions, as ``(i, j, length)``.

    Among blocks of equal length the one that begins earliest in ``a`` wins, then the one that
    begins earliest in ``b``: the matcher's own choice.
    """
    best, best_i, best_j = 0, alo, blo
    i = alo
    while i + best < ahi:
        if best < _BATCH_FROM:
            # Is there a block longer than the best that begins at i?
            j = b.find(a[i : i + best + 1], blo, bhi)
            while j >= 0:
                size = best + 1
                size += _ahead(a, i + size, b, j + size, min(ahi - i, bhi - j) - size)
                best, best_i, best_j = size, i, j
                if i + best >= ahi:
                    break
                j = b.find(a[i : i + best + 1], j + 1, bhi)
            i += 1
            continue
        # Every block longer than the best that begins at i .. i + skip holds this piece.
        skip = (best + 1) // 2
        at = i + skip
        piece = a[at : i + best + 1]
        found = (0, 0, 0)  # length, start in a, start in b
        q = b.find(piece, blo, bhi)
        while q >= 0:
            back = min(skip, q - blo)
            room = min(ahi - at, bhi - q)
            if back + room >= max(found[0], best + 1):
                back = _behind(a, at, b, q, back)
                size = back + len(piece)
                size += _ahead(a, at + len(piece), b, q + len(piece), room - len(piece))
                start = at - back
                if size > best and (
                    size > found[0] or (size == found[0] and (start, q - back) < found[1:])
                ):
                    found = (size, start, q - back)
            q = b.find(piece, q + 1, bhi)
        if found[0]:
            # A longer block may still begin behind this one, but only further on.
            best, best_i, best_j = found
        i += skip + 1
    return best_i, best_j, best


def matching_blocks(a: str, b: str) -> list[Match]:
    """Exactly ``SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()``.

    Blocks in order, neighbours joined, and the empty block ``(len(a), len(b), 0)`` at the end.
    The texts are compared code point by code point. No state is kept: safe in any thread.
    """
    found: list[tuple[int, int, int]] = []
    regions = [(0, len(a), 0, len(b))]
    while regions:
        alo, ahi, blo, bhi = regions.pop()
        i, j, size = _longest(a, b, alo, ahi, blo, bhi)
        if not size:
            continue
        found.append((i, j, size))
        if alo < i and blo < j:
            regions.append((alo, i, blo, j))
        if i + size < ahi and j + size < bhi:
            regions.append((i + size, ahi, j + size, bhi))
    found.sort()
    joined: list[Match] = []
    for i, j, size in found:
        if joined:
            last = joined[-1]
            if last.a + last.size == i and last.b + last.size == j:
                joined[-1] = Match(last.a, last.b, last.size + size)
                continue
        joined.append(Match(i, j, size))
    joined.append(Match(len(a), len(b), 0))
    return joined


def similarity(a: str, b: str) -> float:
    """Exactly ``SequenceMatcher(None, a, b, autojunk=False).ratio()``; 1.0 for two empty texts."""
    length = len(a) + len(b)
    if not length:
        return 1.0
    return 2.0 * sum(block.size for block in matching_blocks(a, b)) / length
