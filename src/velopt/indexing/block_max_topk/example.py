"""Ask a small corpus for its best documents and count how many had to be scored."""

from __future__ import annotations

from velopt.indexing.block_max_topk import BlockMaxIndex, baseline
from velopt.indexing.block_max_topk.benchmark import corpus


def main() -> None:
    documents = corpus(4_000)
    full = baseline.FullIndex(documents)
    index = BlockMaxIndex(documents)
    counts: dict[str, int] = {}
    for weights in documents:
        for word in weights:
            counts[word] = counts.get(word, 0) + 1
    common = sorted(counts, key=lambda word: (-counts[word], word))
    query = {common[5]: 1.0, common[40]: 1.0, common[300]: 1.0}

    usual, quick = full.search(query, 5), index.search(query, 5)
    print(f"{len(documents):,} documents, three query words")
    for document, score in quick.hits:
        print(f"  document {document:>5}  score {score:.3f}")
    print(f"same hits: {usual.hits == quick.hits}")
    print(f"documents scored: {usual.scored:,} without bounds, {quick.scored:,} with bounds")


if __name__ == "__main__":
    main()
