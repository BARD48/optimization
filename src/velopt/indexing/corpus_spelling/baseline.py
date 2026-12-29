"""The plain way to ask the collection: read every permitted text again for each query."""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Mapping
from typing import Any

from velopt.indexing.corpus_spelling.optimized import Restored, restore_from_sample


def restore_by_scanning(
    query: str,
    documents: Mapping[Any, tuple[Hashable, str]],
    *,
    scopes: Iterable[Hashable],
    min_count: int = 2,
    min_share: float = 0.8,
) -> Restored:
    """``documents`` maps a key to (scope, text). All permitted ones are the sample."""
    readable = set(scopes)
    texts = [text for scope, text in documents.values() if scope in readable]
    return restore_from_sample(
        query, texts, max_texts=len(texts), min_count=min_count, min_share=min_share
    )
