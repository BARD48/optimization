"""The usual way: compare the word with every word of the vocabulary."""

from __future__ import annotations

from collections.abc import Iterable


def _within_one_edit(a: str, b: str) -> bool:
    if len(a) > len(b):
        a, b = b, a
    same = 0
    while same < len(a) and a[same] == b[same]:
        same += 1
    return a[same:] == b[same + 1 :] or a[same + 1 :] == b[same + 1 :]


def find(vocabulary: Iterable[str], word: str) -> list[str]:
    """The words of ``vocabulary`` within one edit of ``word``, in their original order.

    Words whose length differs by more than one are skipped without a comparison.
    """
    size = len(word)
    return [
        other
        for other in vocabulary
        if -1 <= len(other) - size <= 1 and _within_one_edit(word, other)
    ]
