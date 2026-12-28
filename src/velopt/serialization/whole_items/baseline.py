"""The usual way: join everything and cut the text where the limit is."""

from __future__ import annotations

from collections.abc import Iterable

from velopt.serialization.whole_items.optimized import Packed, PackItem


def join_and_cut(items: Iterable[PackItem], budget: int, *, separator: str = "\n\n") -> Packed:
    """The first ``budget`` characters. Priorities play no part."""
    whole, cut, unnamed = [], [], []
    texts, start = [], 0
    for item in items:
        texts.append(item.text)
        end = start + len(item.text)
        if end <= budget:
            whole.append(item.name)
        elif start < budget:
            cut.append(item.name)
        else:
            unnamed.append(item.name)
        start = end + len(separator)
    text = separator.join(texts)[:budget]
    return Packed(text, tuple(whole), tuple(cut), (), tuple(unnamed))
